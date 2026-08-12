class LLMError(Exception):
    """Base error for failures while communicating with the configured model."""

    user_message = "The model request failed."


class LLMConnectionError(LLMError):
    user_message = "Could not connect to the model service."


class LLMTimeoutError(LLMError):
    user_message = "The model request timed out."


class LLMServerError(LLMError):
    user_message = "The model service returned a server error."


class LLMRequestError(LLMError):
    user_message = "The model service rejected the request."
