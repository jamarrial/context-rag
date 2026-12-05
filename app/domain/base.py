"""The base class for models that cross the API."""

from pydantic import BaseModel, ConfigDict


class ApiModel(BaseModel):
    """Base class for every model that crosses the API.

    The string written directly under a field becomes that field's
    description in the JSON schema, and so in the API reference.
    ``Field(description=...)`` overrides it.
    """

    model_config = ConfigDict(use_attribute_docstrings=True)
