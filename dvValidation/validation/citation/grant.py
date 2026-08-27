from urllib.error import HTTPError
import requests
from Levenshtein import distance
import re
from typing import Dict, Tuple

AGENCY_MAPPING = {"Deutsche Forschungsgemeinschaft": "DFG", "EU": "European Commission", "EC": "European Commission",
                  "Europa": "European Commission", "European Commission": "European Commission", "MWK": "Baden-Württemberg Ministry of Science, Research and Arts",
                  "Bundesministerium für Bildung und Forschung": "BMBF", }

VALID_AGENCIES = ["DFG", "BMBF", "European Commission", "Baden-Württemberg Ministry of Science, Research and Arts"]

ALLOWED_FOR_OPENAIRE = ["EU", "European Commission", "EC", "Europa"]

MWK_VALUES = ["MWK", "Arts", "Science", "Baden-Württemberg"]

def attributes_available(grant_number):
    if hasattr(grant_number,"number_value") and hasattr(grant_number,"number_agency"):
        return True
    else:
        return False

def validate_grantInformation(grant_number):
    """Validates grantInformation
    Args:
        grant_number (GrantInformation): compound object that includes all grant_number information of a dataset with subfields grant_agency and grant_number
    """

    if attributes_available(grant_number):

        empty_valid, empty_report = grantInfo_isEmpty(grant_number)

        spelling_valid, spelling_report = grantAgency_checkSpelling(grant_number)

        oa_valid, oa_report = validateOpenAIRE(grant_number)

        report = spelling_report, oa_report, empty_report

        if not (oa_valid and spelling_valid and empty_valid):

            return False, report

        elif oa_valid and spelling_valid and empty_valid:

            return True, oa_report

        return None

    else:
        return False, {"loc": "GrantInformation",
                       "message": "DaRUS metadata fields for funding have changed",
                       "proposed-change": "Please check the fields", }


def grantInfo_isEmpty(grant_number):
    """Checks, if grant_number information is (partly) not provided
    Args:
        grant_number (GrantInformation): compound object that includes all grant_number information of a dataset with subfields grant_agency and grant_number
    """
    if not grant_number.number_agency:
        is_valid = False
        if not grant_number.number_value:
            report = {"loc": f"GrantInformation", "message": f"No grant_number information provided. Correct?",
                      "proposed-change": "Please enter a grant number", }
        else:
            report = {"loc": f"GrantInformation/{grant_number.number_value}",
                      "message": f"Grant number {grant_number.number_value} without grant_number agency.",
                      "proposed-change": "Please enter a grant agency", }
    else:
        if not grant_number.number_value:
            is_valid = False
            report = {"loc": f"GrantInformation/{grant_number.number_agency}",
                      "message": f"Grant agency {grant_number.number_agency} without grant_number number.",
                      "proposed-change": "Please enter a grant number", }
        else:
            is_valid = True
            report = {"loc": f"GrantInformation/{grant_number.number_agency}", "message": "Grant number is present",
                      "proposed-change": None, }

    return is_valid, report


def grantAgency_checkSpelling(grant_number) -> Tuple[bool, Dict]:
    """Checks, if grantAgency is known and spelled as expected"""

    if grant_number.number_agency in VALID_AGENCIES:
        # Returns succesful validation and an empty report
        return True, {"loc": f"GrantInformation/{grant_number.number_agency}", "message": "Grant agency is valid",
                      "proposed-change": "OK"}

    if grant_number.number_agency in AGENCY_MAPPING:
        # Correct agency but different spelling
        # Returns invalid and report
        if AGENCY_MAPPING[grant_number.number_agency] == "European Commission" and grant_number.number_value is not None:
            report = {"loc": f"GrantInformation/{grant_number.number_agency}",
                      "message": f"Grant Agency {grant_number.number_agency} not in recommended notation.",
                      "proposed-change": AGENCY_MAPPING[grant_number.number_agency], }
            return False, report
        else:
            return (False, {"loc": f"GrantInformation/{grant_number.number_agency}", "message": f"Grant Agency {grant_number.number_agency} not in recommended "
                                                                                        f"notation.",
                            "proposed-change": AGENCY_MAPPING[grant_number.number_agency], },)

    for mwk in MWK_VALUES:
        mwk_part = mwk.lower()
        if (mwk_part in grant_number.number_agency.lower() and
            grant_number.number_agency is not "Baden-Württemberg Ministry of Science, Research and Arts"
                and grant_number.number_agency is not "BMWK"):
            report = {"loc": f"GrantInformation/{grant_number.number_agency}",
                      "message": f"Grant Agency {grant_number.number_agency} not in recommended notation.",
                      "proposed-change": "Baden-Württemberg Ministry of Science, Research and Arts", }
            return False, report


    for agency in VALID_AGENCIES:
        # Check whether the agency is spelled wrong
        # and return proposed agencies
        lev = distance(agency, grant_number.number_agency)
        if 0 < lev < 3:
            return (False, {"loc": f"GrantInformation/{grant_number.number_agency}", "message": f"Typo in grant_number agency {grant_number.number_agency}.",
                            "proposed-change": grant_number.number_agency, },)

    return (False, {"loc": f"GrantInformation/{grant_number.number_agency}",
                    "message": f"Grant agency '{grant_number.number_agency}' not in valid grant_number agencies.",
                    "proposed-change": "Please check manually."},)


def validateOpenAIRE(grant_number):
    """checks grant_number number of EU projects"""
    if grant_number.number_agency is not None and grant_number.number_agency in ALLOWED_FOR_OPENAIRE:
        if ((grant_number.number_agency == "European Commission" or AGENCY_MAPPING[
            grant_number.number_agency] == "European Commission") and grant_number.number_value is not None):
            pattern = re.match("info:eu-repo/grantAgreement/(.*)/(.*)/(.*)", grant_number.number_value)
            if pattern is not None:
                funder = pattern.group(1)
                program = pattern.group(2)
                number = pattern.group(3)
                try:
                    info = getProjectInfos_OpenAire(number)
                    if info["message"] == "OpenAire-API down":
                        return False, info
                    if info is not None and info["funder"] == funder and info["program"] == program:
                        is_valid = True
                        report = {"loc": f"GrantInformation/{grant_number.number_value}", "message": f"Check of grant_number number: '{grant_number.number_value}' "
                                                                                              f"via API call was successful",
                                                                                              "proposed-change": "OK", }
                    else:
                        is_valid = False
                        report = {"loc": f"GrantInformation/{grant_number.number_value}",
                                  "message": f"Grant number {grant_number.number_value} is not a valid EU project id.",
                                  "proposed-change": "Please check the project id." }
                except (HTTPError, BaseException) as e:
                    report = {"loc": f"GrantInformation/{grant_number.number_value}", "message": f"Not able to check {grant_number.number_value}: {e}",
                              "proposed-change": None, }
                    return False, report

            else:
                is_valid = False
                number = grant_number.number_value
                if number.isdigit():
                    try:
                        info = getProjectInfos_OpenAire(number)
                        if info["message"] == "OpenAire-API down":
                            return False, info
                        if info["projectid"] != "":
                            report = {"loc": f"GrantInformation/{grant_number.number_value}",
                                      "message": f"Grant number {grant_number.number_value} is not in the right format for EU projects.",
                                      "proposed-change": f"info:eu-repo/grantAgreement/{info['funder']}/{info['program']}/{info['projectid']}", }
                        else:
                            report = {"loc": f"GrantInformation/{grant_number.number_value}",
                                      "message": f"Grant number {grant_number.number_value} is not a valid EU project id.",
                                      "proposed-change": "Please check the project id", }
                    except (HTTPError, BaseException) as e:
                        report = {"loc": f"GrantInformation/{grant_number.number_value}", "message": f"Not able to check {grant_number.number_value}: {e}",
                                  "proposed-change": None, }
                        return False, report
                else:
                    report = {"loc": f"GrantInformation/{grant_number.number_value}",
                              "message": f"Not able to check {grant_number.number_value}", "proposed-change": "Please provide a valid funding info number", }
            return is_valid, report
        else:
            return False, {"loc": f"GrantInformation/{grant_number.number_value}", "message": "Grant number is not an EU number",
                          "proposed-change": None}
    else:
        return False, {"loc": f"GrantInformation", "message": "EU Grant agency is not present", "proposed-change": None}


def getProjectInfos_OpenAire(projectid: str):
    info = {"funder": "", "program": "", "projectid": "", "message": ""}

    url = f"https://api.openaire.eu/search/projects?format=json&grantID={projectid}"
    try:
        response = requests.get(url, timeout=15)

        if response.status_code == 200:
            result = response.json()["response"]["results"]
            results = []
            if result and "result" in result:
                results = result.get("result")
            # Iterate over all results and retrieve the one with the corresponding project
            for result in results:
                project = result.get("metadata").get("oaf:entity").get("oaf:project")
                if project.get("code").get("$") == projectid:
                    info["projectid"] = projectid
                    fundinginfo = project.get("fundingtree")
                    if fundinginfo:
                        info["funder"] = fundinginfo.get("funder").get("shortname").get("$")
                        if not fundinginfo.get("funding_level_1") is None:
                            info["program"] = (fundinginfo.get("funding_level_1").get("parent").get("funding_level_0").get("name").get("$"))
                        elif not fundinginfo.get("funding_level_2") is None:
                            info["program"] = (fundinginfo.get("funding_level_2").get("parent").get("funding_level_1").get("parent").get(
                                "funding_level_0").get("name").get("$"))
            return info
        else:
            report = {"loc": f"GrantInformation", "message": "OpenAire-API down", "proposed-change": "OpenAire-API seems to be down", }
            return report

    except (HTTPError, BaseException, requests.exceptions.Timeout) as e:
        report = {"loc": "GrantInformation", "message": "OpenAire-API down", "proposed-change": "OpenAire-API seems to " +
                                                                                                 "be down: " + str(e), }
        return report
