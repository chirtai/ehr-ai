import copy


class ScriptedChat:
    """Stand-in for llm.chat: returns scripted outputs in order and records every call."""

    def __init__(self, *outputs):
        self._outputs = list(outputs)
        self.calls = []                       # deep copies of the kwargs of each call

    def __call__(self, **kwargs):
        self.calls.append(copy.deepcopy(kwargs))
        if not self._outputs:
            raise RuntimeError("no more scripted outputs")
        out = self._outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out