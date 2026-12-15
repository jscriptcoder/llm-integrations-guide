"""Listen in on a model, to see what it proposed and not only what it replied."""

from collections.abc import Sequence

from support_agent.messages import Message, Model, ModelContent, ToolDefinition


class Listener:
    """Passes everything on to the model and keeps the conversation."""

    def __init__(self, model: Model) -> None:
        self._model = model
        self.messages: list[Message] = []

    def __call__(
        self, messages: Sequence[Message], tools: Sequence[ToolDefinition], /
    ) -> ModelContent:
        content = self._model(messages, tools)
        self.messages = [*messages, {"role": "assistant", "content": content}]
        return content
