import json

import yaml
from easyDataverse import Dataverse
from munch import Munch
from pathlib import Path

from dvValidation.functions.functions import validate_by_function

filepath = Path(__file__).parent / 'resources/validation_scheme.yaml'

scheme = yaml.safe_load(open(filepath).read())
scheme = Munch.fromDict(scheme)

lib_name = scheme.get("lib_name")


class Validation:

    def __init__(self, dataverse_url: str, api_token: str):
        self.dataverse = Dataverse(server_url=dataverse_url, api_token=str(api_token))

    def validate_dataset(self, doi):
        implementation = None
        try:
            dataset = self.dataverse.load_dataset(pid=doi, download_files=False)
            total_report = {}

            for name, fields in scheme.metadatablocks.items():

                # Get the block from dataset
                ds_block = dataset.metadatablocks.get("citation")
                block_report = {}

                if not ds_block:
                    print(f"Metadatablock {name} not present in dataset {dataset.p_id}")
                    continue

                # Iterate over validation fields
                for field, config in fields.items():

                    report = {}
                    location = config.get("function")

                    implementation = field

                    ds_field = getattr(ds_block, field)
                    if config.get("mandatory") and not ds_field:
                        block_report[field] = {"message": f"Mandatory field '{field}' is missing.", }
                        continue

                    if location:
                        valid_function = validate_by_function(location, lib_name)

                        if isinstance(ds_field, list):
                            counter = 0
                            for sub_field in ds_field:
                                sub_is_valid, sub_report = valid_function(sub_field)
                                if not sub_is_valid:
                                    report[counter] = sub_report
                                    counter += 1
                                if type(sub_report) is dict:
                                    if "proposed-change" in sub_report:
                                        if type(sub_report["proposed-change"]) is str:
                                            if sub_report["proposed-change"] == "OK":
                                                report[counter] = sub_report
                                                counter += 1
                                    if "proposed-changes" in sub_report:
                                        if type(sub_report["proposed-changes"]) is str:
                                            if sub_report["proposed-changes"] == "OK":
                                                report[counter] = sub_report
                                                counter += 1

                    # Add to general report
                    if report:
                        block_report[field] = report

                if block_report:
                    total_report[name] = block_report

            return json.dumps(total_report, indent=2)
        except BaseException as e:
            errorMessage = (e.__str__()
                            + " in the " + str(implementation) + " implementation.")
            if type(errorMessage) == str:
                return {"ERRORTHROWN": errorMessage}
            else:
                return {"ERRORTHROWN": "Es ist ein Fehler bei der Validierung aufgetreten"}
