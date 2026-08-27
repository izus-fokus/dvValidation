from typing import Callable, Dict
from urllib.error import HTTPError
from urllib.parse import urlparse
import re

import requests

def attributes_available(author):
    if hasattr(author,"name") and hasattr(author,"identifier") and hasattr(author,"identifier_scheme"):
        return True
    else:
        return False

# https://hunj.dev/validate-url-python-django/
def valid_url(to_validate:str) -> bool:
    o = urlparse(to_validate)
    return True if o.scheme and o.netloc else False

def validate_author(author):
    """Validates whether the name of an author is consistent with the given identifier scheme.

    Args:
        author (Author): Compound object that includes all information of an author
    """

    # Initialize report
    if attributes_available(author):

        if author.name is None:
            return False, {"message": "Author", "proposed-changes": "Author missing name"}

        # Get the identifier scheme
        if author.name is not None and author.identifier is None:
            # Search author via ORCID
            author_valid, report = retrieve_by_name_from_orcid(author.name, author.affiliation)

            return author_valid, report

        if author.identifier_scheme == "ORCID" and author.identifier_scheme is not None and author.identifier is not None:
            # Validate identifier

            identifier_scheme = author.identifier_scheme
            scheme_valid_fun = scheme_factory(identifier_scheme)

            author_valid, report = scheme_valid_fun(author)

            return author_valid, report

        else:

            return False, {"message": "Author '{}' has no ORCID. It's a {}".format(author.name, author.identifier_scheme),
                           "proposed-changes": "No ORCID id to check"}

    else:
        return False, {"message": "DaRUS metadata fields for authors have changed",
                       "proposed-changes": "Please check the fields", }


def valid_orcid(orcid):
    orcidID = orcid
    if valid_url(orcid) is True and "https://orcid.org/" in orcid:
        orcidID = str(orcid)[len("https://orcid.org/"):]

    regex = re.compile('(\\d{4}-){3}\\d{3}(\\d|X)')
    match = regex.match(orcidID)

    return bool(match)


def scheme_factory(scheme) -> Callable:
    """Returns a validation function to the corresponding identifier scheme

    Args:
        scheme (IdentifierScheme): Enumeration part of the identifier scheme

    Returns:
        Callable: Corresponding validation scheme.
    """

    scheme_mapping = {"ORCID": validate_orcid}

    return scheme_mapping[scheme]


def validate_orcid(author):
    """Takes an orcid ID and checks consistency to the authors information"""

    # Get data of corresponding ORCID ID

    if not valid_orcid(author.identifier):
        report = {"message": "No valid ORCID present", "proposed-changes": "Please correct the ORCID id: "
                                                                           + author.identifier, }
        return False, report

    elif "https://orcid.org/" in author.identifier:
        orcidID = str(author.identifier)[len("https://orcid.org/"):]
    else:
        orcidID = author.identifier

    url = f"https://pub.orcid.org/v3.0/expanded-search/?q={orcidID}"
    try:
        response = requests.get(url, headers={"Accept": "application/vnd.orcid+json"}, timeout=15)

        if response.status_code == 200:
            results = response.json()["expanded-result"]

            # Iterate over all results and retrieve the one with the corresponding ORCID
            for result in results:
                if result.get("orcid-id") == orcidID:
                    name_valid, name_report = check_names(author, result)
                    return name_valid, name_report

    except (HTTPError, BaseException, requests.exceptions.Timeout) as e:
        report = {"message": "ORCID-API down", "proposed-changes": f"ORCID-API seems to be down:" + e, }
        return False, report


def check_names(author, orcid_entry: Dict):
    """Checks if the names from an author match to the ORCID entry"""

    # Split both names and create a set of words
    orcid_name = ", ".join([str(orcid_entry["family-names"]), str(orcid_entry["given-names"])])
    orcid_names = set(orcid_name.split(" "))

    ds_name = set(author.name.split(" "))

    diff = set(list(orcid_names - ds_name) + list(ds_name - orcid_names))

    if diff:
        is_valid = False
        report = {"message": (
                f"Author name for ORCID entry ('{author.identifier}' matches with '{orcid_name}')  but does not match with " +
                f"('{author.name}') "),
            "proposed-changes": {"name": f"Please use this ORCID name '{orcid_name}'", }
        }
    else:
        is_valid = True
        report = {"message": (
                f"Author name for ORCID entry ('{author.identifier}' matches with '{orcid_name}')"),
                "proposed-changes": "OK"}

    return is_valid, report


def retrieve_by_name_from_orcid(name: str, affiliation: str):
    """Retrieves an ORCID ID from a givebn name.

    Args:
        name (str): Author name of teh Dataverse dataset
        :param name:
        :param affiliation:
    """

    def score_name(target: str, query: str):
        """Matches a name and returns a percent identity"""

        target_set = set(target.split(" "))
        query_set = set(query.split(" "))

        diff = sum([1 for nameVar in query_set if nameVar in target_set])

        return diff / len(target_set)

    # Set up and perform HTTP request
    url = f"https://pub.orcid.org/v3.0/expanded-search/?q={name}"
    try:
        response = requests.get(url, headers={"Accept": "application/vnd.orcid+json"}, timeout=15)
        results = response.json()["expanded-result"]

        # Score all occuring result entries
        matches = []
        matches_orcid_affiliationname = {}
        matches_orcid_affiliatiomatch = {}
        for result in results:
            affiliation_name = "no match"
            affiliation_match = "no match"
            orcid_name = ", ".join([str(result["family-names"]), str(result["given-names"])])
            orcid_id = result["orcid-id"]
            orcid_affiliations = result["institution-name"]

            if affiliation is not None:
                splitted_affiliation = affiliation.split(" ")
                for orcid_affiliation in orcid_affiliations:
                    if affiliation == orcid_affiliation:
                        affiliation_match = "exact"
                        affiliation_name = ("ORCID: \"" + orcid_affiliation + "\" hat einen Treffer für DaRUS: \"" + affiliation + "\"")
                    else:
                        splitted_orcid_affiliation = orcid_affiliation.split(" ")
                        for part in splitted_orcid_affiliation:
                            part = part.strip()
                            if not part.islower():
                                for affiliation_part in splitted_affiliation:
                                    affiliation_part = affiliation_part.strip()
                                    if not affiliation_part.islower():
                                        if affiliation_part != "University" and affiliation_part != "Universität":
                                            if affiliation_part == part:
                                                affiliation_match = "word"
                                                affiliation_name = (
                                                        "ORCID: \"" + orcid_affiliation + "\" hat einen " + "Treffer für DaRUS: \""
                                                        + affiliation + "\"")

            score = score_name(name, orcid_name)
            matches_orcid_affiliationname[orcid_id] = affiliation_name
            matches_orcid_affiliatiomatch[orcid_id] = affiliation_match
            matches.append((orcid_name, orcid_id, score))

        # Sort everything and add all top entries with same score
        matches = sorted(matches, key=lambda x: x[-1], reverse=True)
        best_score = matches[0][-1]

        proposals = [{"name": name, "identifier": orcid_id, "identifier_scheme": "ORCID",
                      "affiliation": matches_orcid_affiliationname[orcid_id], "affiliation_match": matches_orcid_affiliatiomatch[orcid_id], } for
                     name, orcid_id, score in matches if score == best_score]

        return False, {"message": f"Author '{name}' is missing an identifier. The name has been used to retrieve from ORCID and is "
                                  f"attached in"
                                  f"'proposed-changes'.", "proposed-changes": proposals, }
    except (HTTPError, BaseException, requests.exceptions.Timeout) as e:
        report = {"message": "ORCID-API down", "proposed-changes": "ORCID-API seems to be down: " + str(e), }
        return False, report
