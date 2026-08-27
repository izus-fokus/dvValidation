import setuptools
from setuptools import setup

setup(
    name="dvValidation",
    version="1.2.0",
    author="Florian Fritze",
    license="MIT License",
    packages=setuptools.find_packages(),
    include_package_data=True,
    install_requires=[
        "jsonschema==4.26.0",
        "pydantic==2.13.4",
        "jinja2==3.1.6",
        "pandas==3.0.5",
        "munch==4.0.0",
        "levenshtein==0.27.4",
        "SPARQLWrapper==2.0.0",
        "urllib3==2.7.0",
        "easyDataverse==0.4.4",
        "PyYAML==6.0.3",
        "requests==2.34.2",
        "setuptools==84.0.0",
        "inflect==7.5.0",
        "more-itertools==11.1.0",
        "typeguard==4.6.0",
    ],
)
