import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from langchain.agents import create_agent
from langchain.agents.middleware import HumanInTheLoopMiddleware
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from memory import ShopperMemory


class RecordingModel(GenericFakeChatModel):
    prompts: list

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, *args, **kwargs):
        self.prompts.append(messages[0].text)
        return super()._generate(messages, *args, **kwargs)


@tool
def web_search(query: str) -> str:
    """Search the web."""
    return "Brush suede when it's dry."


def memory_found(*contents):
    return SimpleNamespace(memories=[SimpleNamespace(memory_item=SimpleNamespace(content=c)) for c in contents])


class ShopperMemoryTests(unittest.TestCase):
    def run_turn(self, project, user_id="user-1", turns=1, texts=None):
        texts = texts or ["I have the photos now. What next?"] * turns
        replies = iter([AIMessage("Upload the photos to ORD-1001's return.")] * len(texts))
        model = RecordingModel(messages=replies, prompts=[])
        agent = create_agent(
            model,
            system_prompt="You help shoppers.",
            middleware=[ShopperMemory(project, "store")],
            checkpointer=InMemorySaver(),
        )
        config = {"configurable": {"thread_id": "conversation-1"}}
        with patch("memory.get_request_context", return_value=SimpleNamespace(user_id=user_id)):
            for text in texts:
                asyncio.run(agent.ainvoke({"messages": [("user", text)]}, config))
        return model.prompts

    def test_recalls_profile_and_turn_memories_into_the_prompt_and_saves_the_exchange(self):
        project = MagicMock()
        stores = project.beta.memory_stores
        stores.search_memories.side_effect = [
            memory_found("Prefers short answers."),
            memory_found("ORD-1001 backpack arrived with a torn seam.", "Prefers short answers."),
        ]

        prompts = self.run_turn(project)

        profile, turn = (c.kwargs for c in stores.search_memories.call_args_list)
        self.assertEqual(profile, {"name": "store", "scope": "user-1"})
        self.assertEqual(turn["scope"], "user-1")
        self.assertEqual(turn["items"][0]["content"], "I have the photos now. What next?")
        self.assertIn("You help shoppers.", prompts[0])
        self.assertIn("- Prefers short answers.\n- ORD-1001 backpack arrived with a torn seam.", prompts[0])
        self.assertEqual(prompts[0].count("Prefers short answers."), 1)
        saved = stores.begin_update_memories.call_args.kwargs
        self.assertEqual([item["role"] for item in saved["items"]], ["user", "assistant"])
        self.assertEqual(saved["items"][1]["content"], "Upload the photos to ORD-1001's return.")
        stores.begin_update_memories.return_value.result.assert_not_called()

    def test_loads_the_profile_once_per_conversation(self):
        project = MagicMock()
        project.beta.memory_stores.search_memories.return_value = memory_found()

        self.run_turn(project, turns=2)

        calls = project.beta.memory_stores.search_memories.call_args_list
        self.assertEqual(["items" in c.kwargs for c in calls], [False, True, True])

    def test_skips_the_turn_search_for_an_acknowledgment_and_keeps_the_last_memories(self):
        project = MagicMock()
        project.beta.memory_stores.search_memories.side_effect = [
            memory_found(),
            memory_found("ORD-1001 backpack arrived with a torn seam."),
        ]

        prompts = self.run_turn(project, texts=["I have the photos now. What next?", "Thanks!"])

        calls = project.beta.memory_stores.search_memories.call_args_list
        self.assertEqual(["items" in c.kwargs for c in calls], [False, True])
        self.assertIn("ORD-1001 backpack arrived with a torn seam.", prompts[1])

    def test_prompt_is_unchanged_when_nothing_is_recalled(self):
        project = MagicMock()
        project.beta.memory_stores.search_memories.return_value = memory_found()

        self.assertEqual(self.run_turn(project), ["You help shoppers."])

    def test_refuses_to_use_memory_without_a_caller_identity(self):
        project = MagicMock()

        with self.assertRaisesRegex(ValueError, "user ID"):
            self.run_turn(project, user_id=None)
        project.beta.memory_stores.search_memories.assert_not_called()

    def test_saves_once_after_an_approved_tool_resumes_the_turn(self):
        project = MagicMock()
        stores = project.beta.memory_stores
        stores.search_memories.return_value = memory_found()
        search = AIMessage("", tool_calls=[{"name": "web_search", "args": {"query": "suede"}, "id": "call-1"}])
        model = RecordingModel(messages=iter([search, AIMessage("Brush it when it's dry.")]), prompts=[])
        agent = create_agent(
            model,
            tools=[web_search],
            middleware=[
                HumanInTheLoopMiddleware(interrupt_on={"web_search": {"allowed_decisions": ["approve", "reject"]}}),
                ShopperMemory(project, "store"),
            ],
            checkpointer=InMemorySaver(),
        )
        config = {"configurable": {"thread_id": "conversation-1"}}
        with patch("memory.get_request_context", return_value=SimpleNamespace(user_id="user-1")):
            paused = asyncio.run(agent.ainvoke({"messages": [("user", "How do I clean suede?")]}, config))
            self.assertIn("__interrupt__", paused)
            stores.begin_update_memories.assert_not_called()

            asyncio.run(agent.ainvoke(Command(resume={"decisions": [{"type": "approve"}]}), config))

        turn_searches = [c for c in stores.search_memories.call_args_list if "items" in c.kwargs]
        self.assertEqual(len(turn_searches), 1)
        saved = stores.begin_update_memories.call_args.kwargs["items"]
        self.assertEqual(stores.begin_update_memories.call_count, 1)
        self.assertEqual([i["content"] for i in saved], ["How do I clean suede?", "Brush it when it's dry."])


if __name__ == "__main__":
    unittest.main()
