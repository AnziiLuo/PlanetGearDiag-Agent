"""阶段 2：行星齿轮运动学 schema。

定义齿轮齿数 / 拓扑 / 名义转速等输入字段，以及 ``GearConfigValidatorSkill``
最终输出的 ``GearConfigValidationResult``。

阶段 2 的立场：
- 这里 *只* 描述"用户填的齿轮配置"，不直接掺入故障语义；
- ``reliability`` 字段表示理论参照系的可建立程度，不是故障置信度；
- 任何关键字段缺失（例如 ``nominal_speed``）都必须导致 ``insufficient`` 等级，
  以便上游 agent 判定后续频域 / 阶次域工具不可用。
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator


# 行星齿轮 4 种构件的全集；``planet_spin`` 通常作为输出，不作为名义速度的载体。
MemberName = Literal["sun", "ring", "carrier", "planet_spin"]


class NominalSpeed(BaseModel):
    """名义转速 —— 通常来自设备铭牌或资产元数据。

    阶段 2 内部统一使用 Hz；这里同时支持 rpm/hz，由 ``core.units.speed_to_hz``
    在求解前归一化。
    """

    member: Literal["sun", "ring", "carrier"]
    value: float
    unit: Literal["rpm", "hz"] = "rpm"


class GearConfigModel(BaseModel):
    """行星齿轮基本配置。

    所有字段都允许为 ``None`` —— 阶段 2 必须**容错**地接收不完整配置，
    再由 ``GearConfigValidatorSkill`` 给出明确的 errors / warnings。
    直接抛异常会让上传流程在前端崩溃，违反"先记录、再校验"的契约。
    """

    sun_teeth: int | None = Field(default=None, gt=0)
    planet_teeth: int | None = Field(default=None, gt=0)
    ring_teeth: int | None = Field(default=None, gt=0)
    planet_count: int | None = Field(default=None, gt=0)
    fixed_member: Literal["sun", "ring", "carrier"] | None = None
    input_member: Literal["sun", "ring", "carrier"] | None = None
    output_member: Literal["sun", "ring", "carrier"] | None = None
    nominal_speed: NominalSpeed | None = None

    @model_validator(mode="after")
    def _infer_output_member(self) -> "GearConfigModel":
        """单级行星轮系 output_member 自动推断（2026-07-15）。

        {sun, ring, carrier} 中 fixed 与 input 确定后, 输出必为剩余成员
        (ring 固定 + sun 输入 → carrier)。用户无需填写, 也消除"填成固定件"
        这类矛盾输入; 存量资产 (output=None) 在读出校验时同样被补全。
        fixed==input 属非法组合, 交给 GearConfigValidatorSkill 报错, 此处不推断。
        """
        if (
            self.output_member is None
            and self.fixed_member is not None
            and self.input_member is not None
            and self.fixed_member != self.input_member
        ):
            remaining = {"sun", "ring", "carrier"} - {self.fixed_member, self.input_member}
            if len(remaining) == 1:
                self.output_member = remaining.pop()  # type: ignore[assignment]
        return self


class GearConfigValidationResult(BaseModel):
    """齿轮校验结果。

    字段语义：
    - ``is_valid``：整体是否可用于阶段 2 的运动学计算（Willis 求解 + GMF）；
    - ``reliability``：``high`` 表示完全可信；``medium`` / ``low`` 表示可解但有警告；
      ``insufficient`` 表示连基础运动学都缺关键输入；
    - ``unsupported``：构型在阶段 2 暂不支持（例如 carrier fixed / 复合行星齿轮），
      需要明确返回，避免 silently 输出错误结果；
    - ``normalized_config``：经过类型归一化的配置回写，便于下游 skill 复用；
    - ``errors`` / ``warnings`` / ``assumptions``：分别对应阻断、提示、显式假设。
    """

    is_valid: bool
    reliability: Literal["high", "medium", "low", "insufficient"]
    unsupported: bool = False
    normalized_config: GearConfigModel
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
