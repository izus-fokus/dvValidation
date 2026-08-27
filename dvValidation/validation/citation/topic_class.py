from urllib.error import HTTPError
import requests
from urllib.parse import quote

def attributes_available(topic_classification):
    if hasattr(topic_classification,"vocab_uri") and hasattr(topic_classification,"value") and hasattr(topic_classification,
                                                                                                   "vocab"):
        return True
    else:
        return False

def validate_topic(topic_classification):
    """"
    Args:
        :param topic_classification:
    """


    if attributes_available(topic_classification):
        return validate_topic_class(topic_classification)
    else:
        return False, [{"message": "DaRUS metadata fields for keywords have changed",
                        "proposed-changes": "Please check the fields", }]

def validate_topic_class(topic_classification):
    tibapi = 'https://api.terminology.tib.eu/api/search?exact=True&q='
    try:
        normalizedWordRet = ""
        
        normalizedWord = topic_classification.value

        data = requests.get(tibapi + '"' + quote(topic_classification.value) + '"',
                            headers={'Accept': 'application/json', 'caller': 'DARUS'}, timeout=15)

        jsonData = data.json()

        numberOfEntries = jsonData["response"]["numFound"]

        if numberOfEntries > 10:
            numberOfEntries = 10

        if numberOfEntries > 0:

            for position in range(numberOfEntries):
                if "label" in jsonData["response"]["docs"][position]:
                    normalizedWordRet = jsonData["response"]["docs"][position]["label"]

                if "ontology_name" in jsonData["response"]["docs"][position]:
                    vocabulary = (jsonData["response"]["docs"][position]["ontology_name"]).upper()
                    if vocabulary == "DFGFO2024":
                        if "iri" in jsonData["response"]["docs"][position]:
                            vocabulary_url = jsonData["response"]["docs"][position]["iri"]
                            if vocabulary_url == str(topic_classification.vocab_uri) and normalizedWord == normalizedWordRet:
                                description = "Term matches with vocabulary url"
                                terms = [{"term": normalizedWord, "description": description, "vocabulary": "Wikidata",
                                          "vocabulary_url": str(topic_classification.vocab_uri)}]

                                return True, [{
                                    "message": "Keyword '" + normalizedWord + "' matches with controlled vocabulary url",
                                    "proposed-changes": terms, }]

        return retrieve_by_name_from_tib(topic_classification.value,
                                                      "Keyword '" + normalizedWord + "' does not match with vocabulary url")

    except (HTTPError, BaseException, requests.exceptions.Timeout, requests.exceptions.ReadTimeout) as e:
        return False, [{"message": "API down", "proposed-changes": "TIB seems to be down: " + str(e), }]


def retrieve_by_name_from_tib(keyword: str, message: str):
    tibapi = "https://api.terminology.tib.eu/api/search?exact=True&q="
    try:
        splitted = keyword.split(" ")

        normalizedWord = ""

        length = len(splitted)
        counter = 1
        for word in splitted:
            if counter == length:
                normalizedWord = normalizedWord + word.capitalize()
            else:
                normalizedWord = normalizedWord + word.capitalize() + " "
            counter += 1

        data = requests.get(tibapi + quote(normalizedWord), headers={'Accept': 'application/json', 'caller': 'DARUS'}, timeout=15)

        jsonData = data.json()

        terms = []

        entered = {}

        numberOfEntries = jsonData["response"]["numFound"]

        if numberOfEntries > 10:
            numberOfEntries = 10

        if numberOfEntries > 0:

            for position in range(numberOfEntries):
                if "label" in jsonData["response"]["docs"][position]:
                    normalizedWordRet = jsonData["response"]["docs"][position]["label"]
                    splitted = normalizedWordRet.split(" ")

                normalizedWordRet = ""

                length = len(splitted)
                counter = 1
                for word in splitted:
                    if counter == length:
                        normalizedWordRet = normalizedWordRet + word.capitalize()
                    else:
                        normalizedWordRet = normalizedWordRet + word.capitalize() + " "
                    counter += 1
                vocabulary = ""
                if "ontology_name" in jsonData["response"]["docs"][position]:
                    vocabulary = (jsonData["response"]["docs"][position]["ontology_name"]).upper()
                if "iri" in jsonData["response"]["docs"][position]:
                    vocabulary_url = jsonData["response"]["docs"][position]["iri"]
                    description = ""
                    if vocabulary == "DFGFO2024":
                        if "description" in jsonData["response"]["docs"][position]:
                            if type(jsonData["response"]["docs"][position]["description"]) is list and len(jsonData["response"][
                                "docs"][position]["description"]) > 0:
                                description = jsonData["response"]["docs"][position]["description"][0]
                            elif type(jsonData["response"]["docs"][position]["description"]) is str:
                                description = jsonData["response"]["docs"][position]["description"]
                        if entered.get(vocabulary_url) is None:
                            terms = terms + [{"term": normalizedWordRet, "vocabulary": vocabulary,
                                              "description": description, "vocabulary_url": vocabulary_url}]
                            entered[vocabulary_url] = vocabulary_url

                        return False, [{"message": message, "proposed-changes": terms, }]

            return False,  [{"message": message, "proposed-changes": "Keyword '" + normalizedWord + "' not found in TIB"}]

        return False, [{"message": message, "proposed-changes": "Keyword '" + normalizedWord + "' not found in TIB"}]

    except (HTTPError, BaseException, requests.exceptions.Timeout, requests.exceptions.ReadTimeout) as e:
        return False, [{"message": "API down", "proposed-changes": "TIB seems to be down: " + str(e), }]