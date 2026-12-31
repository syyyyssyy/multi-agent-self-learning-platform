"""Group chat executor for the study workspace."""
from agent_framework import Executor, Message, WorkflowContext, handler
from agent_framework.orchestrations import GroupChatBuilder
from agent_framework_orchestrations import (
    GroupChatParticipantMessage, GroupChatRequestMessage, GroupChatResponseMessage,
)

class Teacher(Executor):
    def __init__(self, role, turn):
        super().__init__(id=role)
        self.turn = turn

    @handler
    async def receive(self, message: GroupChatParticipantMessage, ctx: WorkflowContext[None]):
        # Structured session state is authoritative; never feed rejected text back to peers.
        pass

    @handler
    async def speak(self, request: GroupChatRequestMessage, ctx: WorkflowContext[GroupChatResponseMessage]):
        aid, item = await self.turn.act(self.id)
        content = item["content"] if item["status"] == "active" else item["reason"]
        msg = Message("assistant", [aid + " " + content], author_name=self.id)
        await ctx.send_message(GroupChatResponseMessage(msg))
