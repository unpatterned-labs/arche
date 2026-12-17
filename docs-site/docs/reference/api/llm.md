# arche.llm

Language models as proposers. A model proposes; arche's rules verify, and a proposal that fails verification never becomes a value. Offline by default: every hook takes any callable from chat messages to the model's text.

```python
from arche.llm import LLMConfig

config = LLMConfig(provider="ollama", model="llama3.1")
print(config.provider, config.model)
```

::: arche.llm
    options:
      show_root_heading: false
      members:
        - LLMConfig
        - extract_declared
        - DeclaredExtraction
        - build_messages
        - grade_extractions
        - grade_pairs
        - HarnessReport
        - Divergence

::: arche.llm.temporal
    options:
      show_root_heading: true
      members: [LLMTimeExtraction, build_times_messages]

::: arche.llm.temporal_reader
    options:
      show_root_heading: true
      members: [build_time_reader_messages]

::: arche.llm.spatial
    options:
      show_root_heading: true
      members: [LLMPlaceExtraction, build_places_messages, build_reader_messages, extract_places_llm]
