"""Ask, verify, and on a failed check tell the agent why and ask again, at most twice.

An item whose answer never passes gets no decision: it stays as the code rules left it.
"""

from dataclasses import dataclass

from review_agent.items import ReviewItem
from review_agent.runner import Answer, Conversation, Settings
from review_agent.tools import ReviewContext
from review_agent.transport import Transport
from review_agent.verify import verify

MAX_RETRIES = 2


@dataclass(frozen=True)
class Outcome:
    item: ReviewItem
    answer: Answer | None
    figures_moved: tuple[str, ...]
    failures: tuple[str, ...]
    conversation: Conversation

    @property
    def attempts(self) -> int:
        return len(self.failures) + (self.answer is not None)

    @property
    def superseded(self) -> bool:
        """A human override already decides this target, so the decision never
        applies and there is nothing to approve."""
        target = self.item.target
        return (target.kind, target.key) in self.conversation.ctx.human_targets


def retry_message(problems: tuple[str, ...]) -> str:
    listed = "\n".join(f"- {p}" for p in problems)
    return (
        "Code checked that answer and did not accept it:\n"
        f"{listed}\n"
        "Answer again with a decision from the allowed list, citing only rows a tool "
        "showed you. If you cannot, choose the cautious decision."
    )


def review_item(
    ctx: ReviewContext, item: ReviewItem, transport: Transport, settings: Settings
) -> Outcome:
    conversation = Conversation(ctx, item, transport, settings)
    failures: list[str] = []
    for _ in range(MAX_RETRIES + 1):
        result = conversation.ask()
        if isinstance(result, str):
            problems: tuple[str, ...] = (result,)
            moved: tuple[str, ...] = ()
        else:
            verdict = verify(ctx, item, result)
            problems, moved = verdict.problems, verdict.figures_moved
            if not problems:
                return Outcome(item, result, moved, tuple(failures), conversation)
        failures.append("; ".join(problems))
        conversation.tell(retry_message(problems))
    return Outcome(item, None, (), tuple(failures), conversation)
