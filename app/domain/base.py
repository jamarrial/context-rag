"""The base classes for models that cross the API."""

from pydantic import BaseModel, ConfigDict, WithJsonSchema
from pydantic.alias_generators import to_camel

AS_STRING = WithJsonSchema({"type": "string"})
"""Makes a field that holds one of a fixed set a plain string in the API description.

Annotate the field with it: ``state: Annotated[ItemState, AS_STRING]``. The
code still checks the value against the set. The description of the field
lists the values.
"""


class ApiModel(BaseModel):
    """Base class for every model that crosses the API.

    A field is ``snake_case`` in Python and ``camelCase`` in JSON. The string
    written directly under a field becomes that field's description in the
    JSON schema, and so in the API reference. ``Field(description=...)``
    overrides it.
    """

    model_config = ConfigDict(
        use_attribute_docstrings=True,
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
    )


class ApiRequest(ApiModel):
    """Base class for a model that is read from a request body.

    A request names its fields in camelCase only. A field sent under its
    Python name is treated as absent.
    """

    model_config = ConfigDict(validate_by_name=False)
