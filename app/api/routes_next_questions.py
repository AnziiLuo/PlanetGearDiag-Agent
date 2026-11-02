"""阶段四：下一步诊断问题路由 (``/api/next-questions``).

把 next_question_generator + next_best_action_recommender 结合,
对外提供"下一步问题列表"与"是否可执行"的判断。

端点:
- ``GET  /api/next-questions/{session_id}``           : 取最新的下一步问题列表
- ``POST /api/next-questions/{session_id}/generate``  : 显式触发一次生成,允许传 max_questions
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.dependencies import db_dep
from db.repositories.hypothesis_repository import HypothesisRepository
from db.repositories.signal_repository import SignalRepository
from db.repositories.session_repository import SessionRepository
from reasoning.next_best_action_recommender import recommend_next_actions
from reasoning.next_question_generator import generate_next_questions

router = APIRouter(prefix="/api/next-questions", tags=["next_questions"])


class NextQuestionGenerateRequest(BaseModel):
    """阶段 4 next-question 触发请求体。"""

    max_questions: int = 5


def _tachometer_available(session_id: str, db: Session) -> bool:
    """从 session 关联的 signal 元数据中粗略判断 tachometer 是否可用。"""
    session = SessionRepository(db).get(session_id)
    if session is None:
        return False
    sig_repo = SignalRepository(db)
    for signal_id in session.signal_ids:
        signal = sig_repo.get(signal_id)
        if signal and getattr(signal, "tachometer_available", False):
            return True
    return False


def _list_questions(session_id: str, db: Session, max_questions: int) -> list[dict[str, object]]:
    """生成问题 + 推荐动作,合并成单个 JSON 结构。"""
    hypotheses = HypothesisRepository(db).list_by_session(session_id)
    questions = generate_next_questions(session_id, hypotheses, max_questions=max_questions)
    actions = recommend_next_actions(
        questions,
        tachometer_available=_tachometer_available(session_id, db),
    )
    payload: list[dict[str, object]] = []
    for question, action in zip(questions, actions):
        item = question.model_dump(mode="json")
        item["action"] = action
        payload.append(item)
    return payload


@router.get("/{session_id}")
def list_next_questions(session_id: str, max_questions: int = 5, db: Session = Depends(db_dep)) -> dict[str, object]:
    """取下一步诊断问题列表。"""
    return {
        "session_id": session_id,
        "questions": _list_questions(session_id, db, max_questions),
    }


@router.post("/{session_id}/generate")
def generate_next_questions_endpoint(
    session_id: str,
    payload: NextQuestionGenerateRequest | None = None,
    db: Session = Depends(db_dep),
) -> dict[str, object]:
    """显式触发一次下一步问题生成,允许指定 max_questions。"""
    max_questions = payload.max_questions if payload else 5
    return {
        "session_id": session_id,
        "questions": _list_questions(session_id, db, max_questions),
    }
