import gzip
import json
from urllib.error import HTTPError

import inflect
from SPARQLWrapper import SPARQLWrapper, JSON
import requests
import csv
from urllib.parse import quote, urlparse

def get_loterre_vocabularies():
    loterre_search_api = "https://loterre.istex.fr/rest/v1/vocabularies?lang=en"
    try:

        data = requests.get(loterre_search_api,
                            headers={'Accept': 'application/json', 'caller': 'DARUS'}, timeout=15)

        jsonData = data.json()

        return jsonData["vocabularies"]

    except (HTTPError, BaseException, requests.exceptions.Timeout, requests.exceptions.ReadTimeout) as e:
        return False, {"message": "API down", "proposed-changes": "Loterre seems to be down: " + str(e), }

def query_ts_return_csv(endpoint: str, query: str):
    sparql = SPARQLWrapper(endpoint)
    sparql.setTimeout(15)
    results = None
    if endpoint is "https://query.wikidata.org/sparql":
        sparql.agent = "FoKUSUniStuttgartBot/1.0 (https://www.izus.uni-stuttgart.de/fokus/; fokus@izus.uni-stuttgart.de)"
        sparql.addCustomHttpHeader("Accept-Encoding","gzip")
        sparql.setQuery(query)
        sparql.setReturnFormat(JSON)
        response = sparql.query().response.read()
        try:
            unzippedValue = json.loads(gzip.decompress(response).decode("utf-8"))
        except gzip.BadGzipFile:
            unzippedValue = json.loads(response)
        results = unzippedValue
    else:
        sparql.agent = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
        sparql.setQuery(query)
        sparql.setReturnFormat(JSON)
        results = sparql.query().convert()
    rows = ""
    if len(results["head"]["vars"]) == 3:
        for r in results["results"]["bindings"]:
            rows = (rows + r[results["head"]["vars"][0]]['value'] + "," + r[results["head"]["vars"][1]]['value'] + ",\"" +
                    r[results["head"]["vars"][2]]['value'] + "\"\n")
    elif len(results["head"]["vars"]) == 1 and "label" in results["head"]["vars"]:
        for r in results["results"]["bindings"]:
            rows = (rows + "\"" + r["label"]["value"] + "\"\n")
    return rows

def attributes_available(keyword):
    if hasattr(keyword,"term_uri") and hasattr(keyword,"value"):
        return True
    else:
        return False

# https://hunj.dev/validate-url-python-django/
def valid_url(to_validate:str) -> bool:
    o = urlparse(to_validate)
    return True if o.scheme and o.netloc else False

def validate_wikidata(keyword):

    normalizedWord = keyword.value

    wikiPage = False

    if "www.wikidata.org/entity/" in str(keyword.term_uri) or "www.wikidata.org/wiki/" in str(keyword.term_uri):

        subId = ""

        if "http://www.wikidata.org/entity/" in str(keyword.term_uri):
            subId = str(keyword.term_uri)[len("http://www.wikidata.org/entity/"):]
        elif "https://www.wikidata.org/entity/" in str(keyword.term_uri):
            subId = str(keyword.term_uri)[len("https://www.wikidata.org/entity/"):]
        elif "http://www.wikidata.org/wiki/" in str(keyword.term_uri):
            subId = str(keyword.term_uri)[len("http://www.wikidata.org/wiki/"):]
            wikiPage = True
        elif "https://www.wikidata.org/wiki/" in str(keyword.term_uri):
            subId = str(keyword.term_uri)[len("https://www.wikidata.org/wiki/"):]
            wikiPage = True

        statement = (
                    'PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                    + 'PREFIX schema: <http://schema.org/> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>'
                    + 'SELECT ?label WHERE {SERVICE <https://query.wikidata.org/sparql> '
                    + '{wd:'+subId+' rdfs:label ?label.}}')

        try:

            if subId != "":

                qres = query_ts_return_csv("https://query.wikidata.org/sparql", statement)

                liste = qres

                # From https://stackoverflow.com/questions/3305926/python-csv-string-to-array
                reader = None

                if len(liste.split('\n')[-1]) == 0:
                    liste = (liste.split('\n'))[:-1]
                    reader = csv.reader(liste, delimiter=',')
                else:
                    reader = csv.reader(liste.split('\n'), delimiter=',')

                results = list(reader)

                for row in results:
                    if not len(row) == 0:
                        result = row[0]
                        if type(result) is str:
                            result = result.lower()
                        if result == normalizedWord.lower():
                            description = "Term matches with vocabulary url"
                            terms = [{"term": normalizedWord,
                                                  "description": description,
                                                  "vocabulary": "Wikidata",
                                                  "vocabulary_url": str("http://www.wikidata.org/entity/" + subId)}]
                            if not wikiPage:
                                return True, {"message": "Keyword '" + normalizedWord + "' matches with controlled vocabulary url",
                                               "report": terms, }
                            else:
                                return False, [{
                                    "message": "Keyword '" + normalizedWord + "' matches with controlled vocabulary url "
                                                                              "but uses WikiPage instead of Concept URI",
                                    "proposed-changes": terms, }]

                return retrieve_by_name_from_wikidata(keyword.value, "Keyword '" + normalizedWord + "' does not match with vocabulary url")

        except (HTTPError, BaseException) as e:
            return False, {"message": "API down", "proposed-changes": "WikiData seems to be down: " + str(e), }

    elif "wikidata" in str(keyword.term_uri):
        try:
            return retrieve_by_name_from_wikidata(keyword.value,
                                                  "Keyword '" + normalizedWord + "' does not match with vocabulary url")

        except (HTTPError, BaseException) as e:
            return False, {"message": "API down", "proposed-changes": "WikiData seems to be down: " + str(e), }


def search_keyword(keyword):
    """"
    Args:
        :param keyword:
    """

    # Initialize report
    report = {}

    report_all = {}

    p = inflect.engine()

    if attributes_available(keyword):

        if keyword.term_uri is None and not (keyword.value is None or keyword.value == ""):

            plural = p.plural_noun(keyword.value)

            report_plural = {}

            # Search keyword via WikiData
            keyword_valid_wiki_plural, report_wiki_plural = retrieve_by_name_from_wikidata(plural, "")
            # Search keyword via TIB
            keyword_valid_tib_plural, report_tib_plural = retrieve_by_name_from_tib(plural)
            # Search keyword via Loterre
            keyword_valid_loterre_plural, report_loterre_plural = retrieve_by_name_from_loterre_search_api(plural)
            # Search keyword via LOC
            keyword_valid_loc_plural, report_lcsh_plural = retrieve_by_name_from_loc(plural)

            report_plural = report_wiki_plural, report_tib_plural, report_loterre_plural, report_lcsh_plural

            singular = p.singular_noun(keyword.value)

            report_singular = {}

            keyword_valid_wiki_singular = False
            keyword_valid_tib_singular = False
            keyword_valid_loterre_singular = False
            keyword_valid_loc_singular = False

            if singular is not False:

                # Search keyword via WikiData
                keyword_valid_wiki_singular, report_wiki_singular = retrieve_by_name_from_wikidata(singular, "")
                # Search keyword via TIB
                keyword_valid_tib_singular, report_tib_singular = retrieve_by_name_from_tib(singular)
                # Search keyword via Loterre
                keyword_valid_loterre_singular, report_loterre_singular = retrieve_by_name_from_loterre_search_api(singular)
                # Search keyword via LOC
                keyword_valid_loc_singular, report_lcsh_singular = retrieve_by_name_from_loc(singular)

                report_singular = report_wiki_singular, report_tib_singular, report_loterre_singular, report_lcsh_singular

            # Search keyword via WikiData
            keyword_valid_wiki, report_wiki = retrieve_by_name_from_wikidata(keyword.value, "")
            # Search keyword via TIB
            keyword_valid_tib, report_tib = retrieve_by_name_from_tib(keyword.value)
            # Search keyword via Loterre
            keyword_valid_loterre, report_loterre = retrieve_by_name_from_loterre_search_api(keyword.value)
            # Search keyword via LOC
            keyword_valid_loc, report_lcsh = retrieve_by_name_from_loc(keyword.value)

            report = report_wiki, report_tib, report_loterre, report_lcsh

            if report_singular != {}:
                report_all = report_plural , report_singular, report
            else:
                report_all = report_plural, report

            if singular is not False:

                if not (keyword_valid_wiki and keyword_valid_tib and keyword_valid_loterre and keyword_valid_loc and
                keyword_valid_wiki_plural and keyword_valid_tib_plural and keyword_valid_loterre_plural and keyword_valid_loc_plural and
                keyword_valid_wiki_singular and keyword_valid_tib_singular and keyword_valid_loterre_singular and keyword_valid_loc_singular):

                    return False, report_all

                else:

                    return True, None
            else:
                if not (keyword_valid_wiki and keyword_valid_tib and keyword_valid_loterre and keyword_valid_loc and
                        keyword_valid_wiki_plural and keyword_valid_tib_plural and keyword_valid_loterre_plural and keyword_valid_loc_plural):

                    return False, report_all

                else:

                    return True, None
        elif "wikidata" in str(keyword.term_uri) and valid_url(str(keyword.term_uri)):

             valid , report = validate_wikidata(keyword)
             if type(report) is dict:
                 return valid , [report]
             else:
                 return valid, report
        else:
            return True, report

    else:
        return False, [{"message": "DaRUS metadata fields for keywords have changed",
                       "proposed-changes": "Please check the fields", }]


def retrieve_by_name_from_wikidata(keyword: str, message: str):
    """Retrieves a link to a controlled vocabulary from WikiData.

    Args:
        keyword (str): Keyword
        :param keyword:
        :param message:
    """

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

    statement_en = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                    + 'PREFIX schema: <http://schema.org/>'
                    + 'SELECT ?s ?p ?o WHERE {SERVICE <https://query.wikidata.org/sparql> {?s rdfs:label "'
                    + normalizedWord.lower() + '"@en. ?s ?p ?o.}}')
    statement_de = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                    + 'PREFIX schema: <http://schema.org/>'
                    + 'SELECT ?s ?p ?o WHERE {SERVICE <https://query.wikidata.org/sparql> {?s rdfs:label "'
                    + normalizedWord + '"@de. ?s ?p ?o.}}')

    statement_en_desc = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                         + 'PREFIX schema: <http://schema.org/>'
                         + 'SELECT ?s ?p ?description WHERE {SERVICE <https://query.wikidata.org/sparql> '
                         '{ ?s rdfs:label "' + normalizedWord.lower()
                         + '"@en. ?s schema:description ?description. ?s ?p ?description. '
                         'FILTER (langMatches(lang(?description), "en"))}}')
    statement_de_desc = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                         + 'PREFIX schema: <http://schema.org/>'
                         + 'SELECT ?s ?p ?description WHERE {SERVICE <https://query.wikidata.org/sparql> '
                         '{ ?s rdfs:label "' + normalizedWord.lower()
                         + '"@de. ?s schema:description ?description. ?s ?p ?description. '
                         'FILTER (langMatches(lang(?description), "en"))}}')

    try:

        qres = query_ts_return_csv("https://query.wikidata.org/sparql", statement_en)

        liste = qres

        # From https://stackoverflow.com/questions/3305926/python-csv-string-to-array
        reader = None

        if len(liste.split('\n')[-1]) == 0:
            liste = (liste.split('\n'))[:-1]
            reader = csv.reader(liste, delimiter=',')
        else:
            reader = csv.reader(liste.split('\n'), delimiter=',')

        results_en = list(reader)

        qres_desc = query_ts_return_csv("https://query.wikidata.org/sparql", statement_en_desc)

        liste_desc = qres_desc

        # From https://stackoverflow.com/questions/3305926/python-csv-string-to-array
        reader_desc = None
        
        if len(liste_desc.split('\n')[-1]) == 0:
            liste_desc = (liste_desc.split('\n'))[:-1]
            reader_desc = csv.reader(liste_desc, delimiter=',')
        else:
            reader_desc = csv.reader(liste_desc.split('\n'), delimiter=',')

        results_en_desc = list(reader_desc)

        if len(results_en) > 1000:
            statement_en = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                            + 'PREFIX schema: <http://schema.org/>'
                            + 'SELECT ?s ?p ?o WHERE {SERVICE <https://query.wikidata.org/sparql> { ?s rdfs:label "'
                            + normalizedWord.lower() +
                            '"@en. ?s wdt:P31 wd:Q11862829. ?s ?p ?o.}}')
            statement_en_desc = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                                 + 'PREFIX schema: <http://schema.org/>'
                                 + 'SELECT ?s ?p ?description WHERE {SERVICE <https://query.wikidata.org/sparql> '
                                 '{ ?s rdfs:label "' + normalizedWord.lower() +
                                 '"@en. ?s wdt:P31 wd:Q11862829. '
                                 '?s schema:description ?description. '
                                 '?s ?p ?description. FILTER (langMatches(lang(?description), "en"))}}')
            qres = query_ts_return_csv("https://query.wikidata.org/sparql", statement_en)

            liste = qres

            reader = None

            if len(liste.split('\n')[-1]) == 0:
                liste = (liste.split('\n'))[:-1]
                reader = csv.reader(liste, delimiter=',')
            else:
                reader = csv.reader(liste.split('\n'), delimiter=',')

            results_en = list(reader)

            qres_desc = query_ts_return_csv("https://query.wikidata.org/sparql", statement_en_desc)

            liste_desc = qres_desc

            # From https://stackoverflow.com/questions/3305926/python-csv-string-to-array
            reader_desc = None

            if len(liste_desc.split('\n')[-1]) == 0:
                liste_desc = (liste_desc.split('\n'))[:-1]
                reader_desc = csv.reader(liste_desc, delimiter=',')
            else:
                reader_desc = csv.reader(liste_desc.split('\n'), delimiter=',')

            results_en_desc = list(reader_desc)

        terms = []

        entered = {}

        for row in results_en:
            if not len(row) == 0 and not len(row) < 3:
                result = row[2]
                if type(result) is str:
                    result = result.lower()
                if result == normalizedWord.lower():
                    if entered.get(row[0]) is None:
                        entered[row[0]] = normalizedWord.lower()
                        description = ""
                        for row_desc in results_en_desc:
                            if len(row_desc) > 0 and not len(row_desc) < 3:
                                result_desc = row_desc[2]
                                if row[0] == row_desc[0]:
                                    description = result_desc
                        terms = terms + [{"term": normalizedWord,
                                          "description": description,
                                          "vocabulary": "Wikidata", "vocabulary_url": row[0]}]

        qres = query_ts_return_csv("https://query.wikidata.org/sparql", statement_de)

        liste = qres

        reader = None

        if len(liste.split('\n')[-1]) == 0:
            liste = (liste.split('\n'))[:-1]
            reader = csv.reader(liste, delimiter=',')
        else:
            reader = csv.reader(liste.split('\n'), delimiter=',')

        results_de = list(reader)

        qres_desc = query_ts_return_csv("https://query.wikidata.org/sparql", statement_de_desc)

        liste_desc = qres_desc

        # From https://stackoverflow.com/questions/3305926/python-csv-string-to-array

        reader_desc = None

        if len(liste_desc.split('\n')[-1]) == 0:
            liste_desc = (liste_desc.split('\n'))[:-1]
            reader_desc = csv.reader(liste_desc, delimiter=',')
        else:
            reader_desc = csv.reader(liste_desc.split('\n'), delimiter=',')

        results_de_desc = list(reader_desc)

        if len(results_de) > 1000:
            statement_de = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                            + 'PREFIX schema: <http://schema.org/>'
                            + 'SELECT ?s ?p ?o WHERE {SERVICE <https://query.wikidata.org/sparql> { ?s rdfs:label "'
                            + normalizedWord + '"@de. ?s wdt:P31 wd:Q11862829. ?s ?p ?o.}}')

            statement_de_desc = ('PREFIX wdt: <http://www.wikidata.org/prop/direct/> PREFIX wd: <http://www.wikidata.org/entity/> '
                                 + 'PREFIX schema: <http://schema.org/>'
                                 + 'SELECT ?s ?p ?description WHERE {SERVICE <https://query.wikidata.org/sparql> '
                                 '{ ?s rdfs:label "' + normalizedWord + '"@de. ?s wdt:P31 wd:Q11862829. '
                                 '?s schema:description ?description. '
                                 '?s ?p ?description. FILTER (langMatches(lang(?description), "de"))}}')
            qres = query_ts_return_csv("https://query.wikidata.org/sparql", statement_de)

            liste = qres

            reader = None

            if len(liste.split('\n')[-1]) == 0:
                liste = (liste.split('\n'))[:-1]
                reader = csv.reader(liste, delimiter=',')
            else:
                reader = csv.reader(liste.split('\n'), delimiter=',')

            results_de = list(reader)

            qres_desc = query_ts_return_csv("https://query.wikidata.org/sparql", statement_de_desc)

            liste_desc = qres_desc

            # From https://stackoverflow.com/questions/3305926/python-csv-string-to-array

            reader_desc = None

            if len(liste_desc.split('\n')[-1]) == 0:
                liste_desc = (liste_desc.split('\n'))[:-1]
                reader_desc = csv.reader(liste_desc, delimiter=',')
            else:
                reader_desc = csv.reader(liste_desc.split('\n'), delimiter=',')

            results_de_desc = list(reader_desc)

        for row in results_de:
            if not len(row) == 0 and not len(row) < 3:
                result = row[2]
                if result == normalizedWord:
                    if entered.get(row[0]) is None:
                        entered[row[0]] = normalizedWord
                        description = ""
                        for row_desc in results_de_desc:
                            if len(row_desc) > 0 and not len(row_desc) < 3:
                                result_desc = row_desc[2]
                                if row[0] == row_desc[0]:
                                    description = result_desc
                        terms = [{"term": normalizedWord,
                                 "description": description,
                                  "vocabulary": "Wikidata", "vocabulary_url": row[0]}]

        if not len(results_en) == 0 or not len(results_de) == 0:
            if message is "":
                message = "Keyword '" + normalizedWord + "' is missing a controlled vocabulary"

            return False, [{"message": message, "proposed-changes": terms, }]

        else:
            if message is "":
                message = "Keyword not found"

            return False, [{"message": message, "proposed-changes": "Keyword '" + normalizedWord + "' not found in "
                                                                                                   "WikiData"}]

    except (HTTPError, BaseException) as e:
        return False, {"message": "API down", "proposed-changes": "WikiData seems to be down: " + str(e), }


def retrieve_by_name_from_tib(keyword: str):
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
                    if normalizedWordRet is None:
                        continue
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
                vocabulary_url = ""
                if "ontology_name" in jsonData["response"]["docs"][position]:
                    vocabulary = jsonData["response"]["docs"][position]["ontology_name"]
                if "iri" in jsonData["response"]["docs"][position]:
                    vocabulary_url = jsonData["response"]["docs"][position]["iri"]
                description = ""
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

            return False, [{"message": "Keyword '" + normalizedWord + "' is missing a controlled vocabulary",
                            "proposed-changes": terms, }]

        else:

            return False, [{"message": "Keyword not found", "proposed-changes": "Keyword '" + normalizedWord + "' not "
                                                                                                               "found in "
                                                                                                               "TIB"}]

    except (HTTPError, BaseException, requests.exceptions.Timeout, requests.exceptions.ReadTimeout) as e:
        return False, {"message": "API down", "proposed-changes": "TIB seems to be down: " + str(e), }


def retrieve_by_name_from_loterre_search_api(keyword: str):
    loterre_search_api = "https://loterre.istex.fr/rest/v1/search?query="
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

        data = requests.get(loterre_search_api + quote(normalizedWord) + "&lang=en",
                            headers={'Accept': 'application/json', 'caller': 'DARUS'}, timeout=15)

        jsonData = data.json()

        terms = []

        entered = {}

        numberOfEntries = len(jsonData["results"])

        loterre_vocabularies = get_loterre_vocabularies()

        if numberOfEntries > 10:
            numberOfEntries = 10

        if numberOfEntries > 0:

            for position in range(numberOfEntries):
                vocab = ""
                vocabulary_url = ""
                prefLabel = ""
                if "vocab" in jsonData["results"][position]:
                    vocab = jsonData["results"][position]["vocab"]
                if "prefLabel" in jsonData["results"][position]:
                    prefLabel = jsonData["results"][position]["prefLabel"]
                if "uri" in jsonData["results"][position]:
                    vocabulary_url = jsonData["results"][position]["uri"]
                for vocabulary in loterre_vocabularies:
                    if vocabulary.get("id", "") == vocab:
                        vocab = vocabulary.get("title", "")
                        break
                if entered.get(vocabulary_url) is None:
                    terms = terms + [{"term": prefLabel, "vocabulary": vocab,
                                      "description": "", "vocabulary_url": vocabulary_url}]
                    entered[vocabulary_url] = vocabulary_url

            return False, [{"message": "Keyword '" + normalizedWord + "' is missing a controlled vocabulary",
                            "proposed-changes": terms, }]

        else:

            return False, [{"message": "Keyword not found", "proposed-changes": "Keyword '" + normalizedWord + "' not "
                                                                                                               "found in "
                                                                                                               "Loterre"}]

    except (HTTPError, BaseException, requests.exceptions.Timeout, requests.exceptions.ReadTimeout) as e:
        return False, {"message": "API down", "proposed-changes": "Loterre seems to be down: " + str(e), }

def retrieve_by_name_from_loterre(keyword: str):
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

    statement_en = (('PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> '
                     + 'PREFIX skos: <http://www.w3.org/2004/02/skos/core#>'
                     + 'SELECT ?s ?p ?o WHERE {SERVICE '
                     '<https://sparql-endpoint.loterre.fr/LoterreVocabularies/sparql> {?s '
                     'skos:prefLabel "') + normalizedWord.lower() +
                    '"@en. ?s ?p ?o.}}')
    statement_en_desc = (('PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#> '
                         + 'PREFIX skos: <http://www.w3.org/2004/02/skos/core#>'
                         + 'SELECT ?s ?p ?o WHERE {SERVICE <https://sparql-endpoint.loterre.fr/LoterreVocabularies/sparql> '
                         '{?s skos:prefLabel "') + normalizedWord.lower() +
                         '"@en. ?s skos:definition ?o. ?s ?p ?o.}}')
    try:
        qres = query_ts_return_csv("https://sparql-endpoint.loterre.fr/LoterreVocabularies/sparql", statement_en)

        liste = qres

        reader = csv.reader(liste.split('\n'), delimiter=',')

        results_en = list(reader)

        qres_desc = query_ts_return_csv("https://sparql-endpoint.loterre.fr/LoterreVocabularies/sparql", statement_en_desc)

        liste_desc = qres_desc

        reader_desc = csv.reader(liste_desc.split('\n'), delimiter=',')

        results_en_desc = list(reader_desc)

        terms = []

        entered = {}

        for row in results_en:
            if not len(row) == 0:
                result = row[2]
                if type(result) is str:
                    result = result.lower()
                if result == normalizedWord.lower():
                    if entered.get(row[0]) is None:
                        entered[row[0]] = normalizedWord.lower()
                        description = ""
                        for row_desc in results_en_desc:
                            if len(row_desc) > 0:
                                if row_desc[0] == row[0]:
                                    description = row_desc[2]
                        terms = terms + [{"term": normalizedWord, "vocabulary": "Loterre Chemistry Vocabulary",
                                          "description": description, "vocabulary_url": row[0]}]

        if not len(results_en[0]) == 0:

            return False, [{"message": "Keyword '" + normalizedWord + "' is missing a controlled vocabulary",
                            "proposed-changes": terms, }]

        else:

            return False, [{"message": "Keyword not found", "proposed-changes": "Keyword '" + normalizedWord + "' not "
                                                                                                               "found in "
                                                                                                               "Loterre"}]

    except (HTTPError, BaseException) as e:
        return False, {"message": "API down", "proposed-changes": "Loterre seems to be down: " + str(e), }


def retrieve_by_name_from_loc(keyword: str):
    locapi = "https://id.loc.gov/authorities/subjects/suggest?q="
    try:
        data = requests.get(locapi + quote(keyword), headers={'Accept': 'application/json'}, timeout=15)

        jsonData = data.json()

        terms = []

        entered = {}

        wordNotFound = ""
        splitted = keyword.split(" ")

        length = len(splitted)
        counter = 1
        for word in splitted:
            if counter == length:
                wordNotFound = wordNotFound + word.capitalize()
            else:
                wordNotFound = wordNotFound + word.capitalize() + " "
            counter += 1

        numberOfEntries = len(jsonData[1])

        if numberOfEntries > 10:
            numberOfEntries = 10

        if numberOfEntries > 0:

            for position in range(numberOfEntries):
                normalizedWord = jsonData[1][position]
                splitted = normalizedWord.split(" ")

                normalizedWord = ""

                length = len(splitted)
                counter = 1
                for word in splitted:
                    if counter == length:
                        normalizedWord = normalizedWord + word.capitalize()
                    else:
                        normalizedWord = normalizedWord + word.capitalize() + " "
                    counter += 1
                vocabulary_url = jsonData[3][position]
                if entered.get(vocabulary_url) is None:
                    terms = terms + [{"term": normalizedWord, "vocabulary": "LCSH",
                                      "description": "",
                                      "vocabulary_url": vocabulary_url}]
                    entered[vocabulary_url] = vocabulary_url

            return False, [{"message": "Keyword '" + wordNotFound + "' is missing a controlled vocabulary",
                            "proposed-changes": terms, }]

        else:

            return False, [{"message": "Keyword not found", "proposed-changes": "Keyword '" + wordNotFound + "' not found "
                                                                                                             "in LCSH"}]

    except (HTTPError, BaseException, requests.exceptions.Timeout, requests.exceptions.ReadTimeout) as e:
        return False, {"message": "API down", "proposed-changes": "LOC seems to be down: " + str(e), }
