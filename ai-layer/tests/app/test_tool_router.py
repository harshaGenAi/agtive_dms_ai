"""Smaller tool definitions (tool_schema) and routing of tools per question (tool_router)."""
import json

from langchain_core.tools import StructuredTool
from langchain_core.utils.function_calling import convert_to_openai_tool

import tools
from app.chat.tool_router import MIN_TOOLS_TO_ROUTE, route, words
from app.chat.tool_schema import compact_schema, compact_tool


# ---- compact_schema ----
def test_an_optional_argument_loses_its_null_alternative_and_default():
    schema = {"type": "object", "properties": {
        "status": {"anyOf": [{"type": "string"}, {"type": "null"}], "default": None, "description": "Order status"},
        "limit": {"anyOf": [{"type": "integer"}, {"type": "null"}], "default": None},
    }}
    out = compact_schema(schema)
    assert out["properties"]["status"] == {"type": "string", "description": "Order status"}
    assert out["properties"]["limit"] == {"type": "integer"}


def test_enums_required_and_real_defaults_are_kept():
    schema = {"type": "object", "required": ["id"], "properties": {
        "id": {"type": "string"},
        "priority": {"anyOf": [{"enum": ["High", "Low"], "type": "string"}, {"type": "null"}], "default": None},
        "sort": {"type": "string", "default": "asc"},
        "either": {"anyOf": [{"type": "string"}, {"type": "integer"}, {"type": "null"}], "default": None},
    }}
    out = compact_schema(schema)
    assert out["required"] == ["id"]
    assert out["properties"]["priority"] == {"enum": ["High", "Low"], "type": "string"}
    assert out["properties"]["sort"]["default"] == "asc"
    assert out["properties"]["either"]["anyOf"] == [{"type": "string"}, {"type": "integer"}]


def test_every_real_tool_keeps_its_arguments_required_list_and_enums():
    for tool in tools.REGISTRY + tools.FILE_REGISTRY:
        before = convert_to_openai_tool(tool)["function"]
        after = convert_to_openai_tool(compact_tool(tool))["function"]
        assert after["name"] == before["name"] and after["description"] == before["description"]
        b, a = before["parameters"], after["parameters"]
        assert set(a.get("properties", {})) == set(b.get("properties", {})), tool.name
        assert a.get("required") == b.get("required"), tool.name
        for key, spec in b.get("properties", {}).items():
            if "enum" in json.dumps(spec):
                assert "enum" in json.dumps(a["properties"][key]), (tool.name, key)


def test_the_compact_definitions_are_smaller():
    some = tools.REGISTRY[:60]
    full = sum(len(json.dumps(convert_to_openai_tool(t))) for t in some)
    small = sum(len(json.dumps(convert_to_openai_tool(compact_tool(t)))) for t in some)
    assert small < full * 0.95


# ---- routing ----
def fake_tool(name, description, module, args=("q",)):
    return StructuredTool(name=name, description=description, func=lambda **k: "", metadata={"module": module},
                          args_schema={"type": "object", "properties": {a: {"type": "string"} for a in args}})


def toolbox():
    """30 made-up tools in three modules, so the router has something to choose from."""
    out = []
    for m, topic in (("M1", "order"), ("M2", "invoice"), ("M3", "inventory")):
        for i in range(10):
            out.append(fake_tool(f"{'list' if i % 2 else 'get'}_{topic}_{i}", f"Reads {topic} number {i}. Use for {topic} questions.", m))
    return out


def test_words_drop_plurals_stopwords_and_tense():
    assert words("Which invoices are overdue?") == ["invoice", "overdue"]
    assert words("orders delivered") == ["order", "deliver"]
    assert words("list_my_orders") == ["order"]


def test_few_tools_are_all_offered():
    few = toolbox()[: MIN_TOOLS_TO_ROUTE - 1]
    assert route(few, "invoices") == few


def test_a_clear_question_gets_the_matching_module_only():
    box = toolbox()
    offered = route(box, "Show me the overdue invoices")
    names = {t.name for t in offered}
    assert 0 < len(offered) < len(box)
    assert sum("invoice" in n for n in names) == 10  # the whole module travels together
    assert not any("inventory" in n for n in names)


def test_a_question_with_no_matching_word_gets_every_tool():
    box = toolbox()
    assert route(box, "tell me a joke") == box
    assert route(box, "") == box


def test_a_short_follow_up_keeps_the_topic_of_the_previous_question():
    box = toolbox()
    offered = route(box, "and last month?", previous_question="Show me the invoice list")
    assert any("invoice" in t.name for t in offered)


def test_the_order_of_the_tools_is_kept():
    box = toolbox()
    offered = route(box, "inventory")
    assert offered == [t for t in box if t in offered]
