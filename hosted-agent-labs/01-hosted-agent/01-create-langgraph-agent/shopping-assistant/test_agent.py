import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

from langchain_core.language_models.fake_chat_models import FakeMessagesListChatModel
from langchain_core.messages import AIMessage

from main import build_agent, run_local_chat
from store_tools import create_return


class ToolCallingFakeModel(FakeMessagesListChatModel):
    def bind_tools(self, tools, **kwargs):
        return self


def make_model():
    return ToolCallingFakeModel(
        responses=[
            AIMessage(content="ORD-1001 contains the Trail Daypack."),
            AIMessage(content="That daypack cost $69."),
        ]
    )


class LocalChatTests(unittest.TestCase):
    def test_follow_up_retains_history_only_in_the_same_thread_and_graph(self):
        graph = build_agent(make_model())
        config = {"configurable": {"thread_id": "local-chat"}}
        first = graph.invoke(
            {"messages": [{"role": "user", "content": "Look up ORD-1001."}]},
            config,
        )
        second = graph.invoke(
            {"messages": [{"role": "user", "content": "What did that daypack cost?"}]},
            config,
        )

        self.assertEqual(second["messages"][:2], first["messages"])
        self.assertEqual(len(second["messages"]), 4)
        self.assertEqual(graph.get_state(config).values["messages"], second["messages"])

        for fresh_graph, fresh_config in (
            (graph, {"configurable": {"thread_id": "another-chat"}}),
            (build_agent(make_model()), config),
        ):
            with self.subTest(thread=fresh_config, new_graph=fresh_graph is not graph):
                result = fresh_graph.invoke(
                    {"messages": [{"role": "user", "content": "Hello."}]},
                    fresh_config,
                )
                self.assertEqual(len(result["messages"]), 2)
                self.assertEqual(result["messages"][0].content, "Hello.")

    def test_chat_prints_each_turn_reply_once(self):
        output = StringIO()
        with (
            patch(
                "builtins.input",
                side_effect=[
                    "Look up ORD-1001.",
                    "What did that daypack cost?",
                    "exit",
                ],
            ),
            redirect_stdout(output),
        ):
            run_local_chat(build_agent(make_model()))

        text = output.getvalue()
        self.assertEqual(
            text.count("Assistant: ORD-1001 contains the Trail Daypack."), 1
        )
        self.assertEqual(text.count("Assistant: That daypack cost $69."), 1)


class ReturnPreviewTests(unittest.TestCase):
    def test_eligible_return_is_an_unsaved_preview(self):
        result = create_return.invoke(
            {"order_id": "ORD-1001", "reason": "Too small", "unused_with_tags": True}
        )

        self.assertEqual(result["status"], "prepared")
        self.assertFalse(result["request_saved"])
        self.assertEqual(result["refund_status"], "not_issued")


if __name__ == "__main__":
    unittest.main()
