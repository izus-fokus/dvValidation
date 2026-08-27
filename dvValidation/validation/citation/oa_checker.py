import requests

def attributes_available(publication):
    if hasattr(publication,"id_number"):
        return True
    else:
        return False

def download_url_from_related_pub_doi(publication, email="darus-publikation@izus.uni-stuttgart.de"):
    if attributes_available(publication):

        crossref_agency_base_url = "https://api.crossref.org/works/"
        if publication.id_number is None or not publication.id_type == "doi":
            response = {"message": "No DOI in related publication available",
                        "proposed-changes": f"Please fill in the DOI"}
            return False, response
        wrong_doi = "https://doi.org/"
        wrong_doi_2 = "doi.org/"
        if type(publication.id_number) is str:
            if publication.id_number.find(wrong_doi) != -1:
                corrected_doi = publication.id_number.replace(wrong_doi, "")
                crossref_agency_url = crossref_agency_base_url + corrected_doi + "/agency"
            else:
                corrected_doi = publication.id_number.replace(wrong_doi_2, "")
                crossref_agency_url = crossref_agency_base_url + corrected_doi + "/agency"
        else:
            crossref_agency_url = crossref_agency_base_url + publication.id_number + "/agency"
        # print(f'Crossref url:{crossref_agency_url}')
        try:
            response = requests.get(crossref_agency_url, timeout=15)
            if response.status_code == 200:
                crossref_data = response.json()
                agency = crossref_data["message"]["agency"]["id"]
                # print(f"The DOI granting agency is {agency}")
                if agency == "datacite":
                    datacite_base_url = "https://api.datacite.org/dois/"
                    datacite_url = datacite_base_url + publication.id_number
                    # print(f"The DataCite URL is {datacite_url}")
                    try:
                        response = requests.get(datacite_url, timeout=15)
                        if response.status_code == 200:
                            datacite_data = response.json()
                            publisher = datacite_data['data']['attributes']['publisher']
                            # print(f'The related pulication is an open-accessed {publisher} article')
                            download_url = datacite_data['data']['attributes']['url']
                            pdf_download_url = ""
                            if publisher == 'arXiv' and download_url:
                                pdf_download_url = download_url.replace("/abs/",
                                                                        "/pdf/")
                            else:
                                pdf_download_url = download_url
                                # print(f'The corresponding pdf_download_url is: {pdf_download_url}')  # return pdf_download_url  # else:TODO
                            response = {"message": f"The related pulication with DOI '{publication.id_number}' is an open-accessed {publisher} "
                                                   f"article",
                                        "proposed-changes": "OK", "download_url": ("The corresponding " +
                                                                                    f"pdf_download_url is: {pdf_download_url}")}
                            return True, response
                        else:
                            code = response.status_code
                            response = {"message": f"Failed to retrieve data from DataCite api {datacite_url} for DOI {publication.id_number}.",
                                        "proposed-changes": "Status code: " + str(code)}
                        return False, response
                    except (Exception, BaseException, requests.exceptions.Timeout) as e:
                        response = {"message": f"Error occurred while retrieving data from Crossref api {datacite_url} for DOI "
                                               f"{publication.id_number}. ",
                                    "proposed-changes": f"Error: {str(e)}"}
                        return False, response
                elif agency == "crossref":
                    unpaywall_base_url = "https://api.unpaywall.org/v2/"
                    unpaywall_url = unpaywall_base_url + publication.id_number + "?email=" + email
                    # print(f'Unpaywall API url: {unpaywall_url}')
                    try:
                        response = requests.get(unpaywall_url, timeout=15)
                        if response.status_code == 200:
                            unpaywall_data = response.json()
                            genre = unpaywall_data["genre"]
                            journal_name = unpaywall_data["journal_name"]
                            is_oa = unpaywall_data["is_oa"]
                            if is_oa:
                                pdf_download_url = unpaywall_data["best_oa_location"]["url_for_pdf"]
                                if pdf_download_url:
                                    response = {"message": f"The related publication with DOI '{publication.id_number}' is an open-accessed"
                                                           f" {genre} in {journal_name}",
                                                "proposed-changes": "OK", "download_url": ("The corresponding " +
                                                                                          f"pdf_download_url is: {pdf_download_url}")}
                                    return True, response
                                else:
                                    # Search for non-null values for 'url_for_pdf'
                                    pdf_download_urls = find_urls(unpaywall_data)
                                    pdf_download_URLS = ""
                                    if pdf_download_urls:
                                        for pdf_download_url in pdf_download_urls:
                                            pdf_download_URLS = pdf_download_URLS + pdf_download_url + ", "
                                        pdf_download_URLS = pdf_download_URLS[0:-2]
                                        response = {"message": f"The related publication with DOI '{publication.id_number}' is an "
                                                                f"open-accessed {genre} in {journal_name}",
                                                    "proposed-changes": "OK", "download_url": ("The corresponding " +
                                                                                               f"downloadurl is: {pdf_download_URLS}")}
                                        return True, response
                                    else:
                                        response = {
                                            "message": f"The related publication with DOI '{publication.id_number}' is an "
                                                       f"open-accessed {genre} in {journal_name}",
                                            "proposed-changes": f"There are no download urls available"}
                            else:
                                response = {"message": f"The related pulication is not an open-accessed {genre} in {journal_name}.",
                                            "proposed-changes": "Request for a preprint"}
                            return False, response
                        else:
                            response = {"message": f"Failed to retrieve data from Unpaywall api {unpaywall_url} "
                                                   f"for DOI {publication.id_number}. ",
                                        "proposed-changes": f"Status code: {response.status_code}"}
                            return False, response
                    except (Exception, BaseException, requests.exceptions.Timeout) as e:
                        response = {"message": f"Error occurred while retrieving data from Unpaywall api {unpaywall_url} for DOI "
                                               f"{publication.id_number}. ", "proposed-changes": f"Error: {str(e)}"}
                        return False, response
            else:
                response = {"message": f"Failed to retrieve data from Crossref api {crossref_agency_url} for DOI {publication.id_number}. ",
                            "proposed-changes": f"Status code: {response.status_code}"}
                return False, response
        except (Exception, BaseException, requests.exceptions.Timeout) as e:
            response = {"message": f"Error occurred while retrieving data from Crossref api {crossref_agency_url} "
                                   f"for DOI {publication.id_number}.",
                        "proposed-changes": f"Error: {str(e)}"}
            return False, response

    else:
        return False, {"message": "DaRUS metadata fields for publication have changed",
                       "proposed-changes": "Please check the fields", }


def find_urls(data_dict, urls=None):
    if urls is None:
        urls = []
    if isinstance(data_dict, dict):
        for key, value in data_dict.items():
            if key == 'url_for_pdf' and value:
                urls.append(value)
            elif isinstance(value, dict) or isinstance(value, list):
                find_urls(value, urls)
    elif isinstance(data_dict, list):
        for item in data_dict:
            find_urls(item, urls)
    return urls
