/**
 * §1 齿轮结构 — 历史资产下拉 / 自定义齿数表单 切换.
 *
 * 注意: 转速不在这里, 跟着信号走 (SignalSourceSection). 这里只描述齿轮的"机械固有属性":
 * 齿数 / 拓扑 (固定件/输入件). 后端 nominal_speed 由 startSequence 提交时注入.
 */
import { useState, useEffect } from "react";
import { useAssets } from "@/hooks/useAssets";
import { HistoryDropdown } from "./HistoryDropdown";
import { SectionHeading } from "@/components/typo/SectionHeading";
import { useLanguage } from "@/i18n";
import type { GearSelection, GearTeethConfig } from "./sidebar-types";
import type { Member } from "@/api/types";

interface Props {
  value: GearSelection;
  onChange: (v: GearSelection) => void;
}

const MEMBERS: Member[] = ["sun", "ring", "carrier"];

const DEFAULT_TEETH: GearTeethConfig = {
  sun_teeth: 34,
  planet_teeth: 36,
  ring_teeth: 106,
  planet_count: 4,
  fixed_member: "ring",
  input_member: "sun",
};

const INPUT_CLS =
  "w-full border border-rule bg-paper-soft px-2 py-1 text-[13px] text-ink focus:border-ink focus:outline-none";

export function GearConfigSection({ value, onChange }: Props) {
  const { t } = useLanguage();
  const { data: assets = [], isLoading } = useAssets();

  const [reuseDraft, setReuseDraft] = useState<string | null>(
    value.mode === "reuse" ? value.assetId : null,
  );
  const [createDraft, setCreateDraft] = useState(
    value.mode === "create"
      ? value.draft
      : {
          asset_name: "planetary-demo",
          gearbox_type: "planetary_single_stage",
          gear_config: DEFAULT_TEETH,
          sensors: [],
        },
  );

  useEffect(() => {
    if (value.mode === "reuse") {
      onChange({ mode: "reuse", assetId: reuseDraft });
    } else {
      onChange({ mode: "create", draft: createDraft });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value.mode, reuseDraft, createDraft]);

  return (
    <section className="space-y-2">
      <SectionHeading
        index="§1"
        title={t("齿轮结构")}
        meta="GEAR TOPOLOGY"
      />
      <div className="flex gap-4 text-[11px] font-mono uppercase tracking-entry">
        <label className="flex items-center gap-1.5 text-ink cursor-pointer">
          <input
            type="radio"
            className="accent-ink"
            checked={value.mode === "reuse"}
            onChange={() => onChange({ mode: "reuse", assetId: reuseDraft })}
          />
          {t("复用")}
        </label>
        <label className="flex items-center gap-1.5 text-ink cursor-pointer">
          <input
            type="radio"
            className="accent-ink"
            checked={value.mode === "create"}
            onChange={() => onChange({ mode: "create", draft: createDraft })}
          />
          {t("新建")}
        </label>
      </div>
      {value.mode === "reuse" ? (
        <HistoryDropdown
          items={assets.map((a) => ({
            id: a.asset_id,
            label: `${a.asset_name} · ${a.gearbox_type}`,
          }))}
          value={reuseDraft}
          onSelect={(id) => setReuseDraft(id)}
          placeholder={`— ${t("选择资产")} —`}
          storageKey="pgd.hiddenAssets"
          disabled={isLoading}
        />
      ) : (
        <div className="space-y-2 border border-rule bg-paper-deep p-2.5">
          <LabeledInput
            label="asset_name"
            value={createDraft.asset_name}
            onChange={(v) =>
              setCreateDraft({ ...createDraft, asset_name: v })
            }
          />
          <div className="grid grid-cols-2 gap-2">
            <LabeledNumber
              label="sun_teeth"
              value={createDraft.gear_config.sun_teeth}
              onChange={(v) =>
                setCreateDraft({
                  ...createDraft,
                  gear_config: { ...createDraft.gear_config, sun_teeth: v },
                })
              }
            />
            <LabeledNumber
              label="planet_teeth"
              value={createDraft.gear_config.planet_teeth}
              onChange={(v) =>
                setCreateDraft({
                  ...createDraft,
                  gear_config: { ...createDraft.gear_config, planet_teeth: v },
                })
              }
            />
            <LabeledNumber
              label="ring_teeth"
              value={createDraft.gear_config.ring_teeth}
              onChange={(v) =>
                setCreateDraft({
                  ...createDraft,
                  gear_config: { ...createDraft.gear_config, ring_teeth: v },
                })
              }
            />
            <LabeledNumber
              label="planet_count"
              value={createDraft.gear_config.planet_count}
              onChange={(v) =>
                setCreateDraft({
                  ...createDraft,
                  gear_config: { ...createDraft.gear_config, planet_count: v },
                })
              }
            />
          </div>
          <div className="grid grid-cols-2 gap-2">
            <LabeledSelect
              label="fixed_member"
              value={createDraft.gear_config.fixed_member ?? ""}
              options={MEMBERS}
              onChange={(v) =>
                setCreateDraft({
                  ...createDraft,
                  gear_config: {
                    ...createDraft.gear_config,
                    fixed_member: (v || null) as Member | null,
                  },
                })
              }
            />
            <LabeledSelect
              label="input_member"
              value={createDraft.gear_config.input_member ?? ""}
              options={MEMBERS}
              onChange={(v) =>
                setCreateDraft({
                  ...createDraft,
                  gear_config: {
                    ...createDraft.gear_config,
                    input_member: (v || null) as Member | null,
                  },
                })
              }
            />
          </div>
        </div>
      )}
    </section>
  );
}

function FieldLabel({ children }: { children: React.ReactNode }) {
  return (
    <span className="font-mono text-[10px] tracking-entry uppercase text-ink-400">
      {children}
    </span>
  );
}

function LabeledInput({
  label,
  value,
  onChange,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <label className="block space-y-0.5">
      <FieldLabel>{label}</FieldLabel>
      <input
        className={INPUT_CLS}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

function LabeledNumber({
  label,
  value,
  onChange,
}: {
  label: string;
  value: number | null | undefined;
  onChange: (v: number | null) => void;
}) {
  return (
    <label className="block space-y-0.5">
      <FieldLabel>{label}</FieldLabel>
      <input
        type="number"
        className={`${INPUT_CLS} font-mono`}
        value={value ?? ""}
        onChange={(e) =>
          onChange(e.target.value === "" ? null : Number(e.target.value))
        }
      />
    </label>
  );
}

function LabeledSelect({
  label,
  value,
  options,
  onChange,
}: {
  label: string;
  value: string;
  options: readonly string[];
  onChange: (v: string) => void;
}) {
  return (
    <label className="block space-y-0.5">
      <FieldLabel>{label}</FieldLabel>
      <select
        className={INPUT_CLS}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      >
        <option value="">—</option>
        {options.map((o) => (
          <option key={o} value={o}>
            {o}
          </option>
        ))}
      </select>
    </label>
  );
}
