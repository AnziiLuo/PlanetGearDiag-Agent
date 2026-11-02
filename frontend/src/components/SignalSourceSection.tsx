/**
 * §2 诊断信号 — 历史信号下拉 / 上传新文件 切换 + 采集工况 (转速 / 速度构件).
 *
 * 转速属于采集工况, 跟着信号走:
 * - upload 模式: 转速必填, startSequence 把它塞进 /api/signals/upload 的 multipart
 * - reuse 模式:  优先显示 signal.nominal_speed (本次采集真值); 历史信号若没有该字段
 *               (Phase 1 之前上传的), 兜底显 asset.gear_config.nominal_speed
 */
import { useEffect, useState } from "react";
import { useSignalsByAsset } from "@/hooks/useSignals";
import { useAssets } from "@/hooks/useAssets";
import { HistoryDropdown } from "./HistoryDropdown";
import { SectionHeading } from "@/components/typo/SectionHeading";
import { useLanguage } from "@/i18n";
import { Rule } from "@/components/typo/Rule";
import type { OperatingCondition, SignalSelection } from "./sidebar-types";
import type { Member } from "@/api/types";

interface Props {
  value: SignalSelection;
  onChange: (v: SignalSelection) => void;
  filterAssetId: string | null;
}

const MEMBERS: Member[] = ["sun", "ring", "carrier"];
const DEFAULT_OPERATING: OperatingCondition = {
  nominal_speed_rpm: 1800,
  nominal_speed_member: "sun",
};

const INPUT_CLS =
  "w-full border border-rule bg-paper-soft px-2 py-1 text-[13px] text-ink focus:border-ink focus:outline-none";

function FieldLabel({ children }: { children: React.ReactNode }) {
  return (
    <span className="font-mono text-[10px] tracking-entry uppercase text-ink-400">
      {children}
    </span>
  );
}

export function SignalSourceSection({ value, onChange, filterAssetId }: Props) {
  const { language, t } = useLanguage();
  const { data: signals = [], isLoading } = useSignalsByAsset(filterAssetId);
  const { data: assets = [] } = useAssets();
  const selectedAsset = assets.find((a) => a.asset_id === filterAssetId);
  const assetSpeed = selectedAsset?.gear_config?.nominal_speed ?? null;

  const [reuseDraft, setReuseDraft] = useState<string | null>(
    value.mode === "reuse" ? value.signalId : null,
  );
  const [uploadDraft, setUploadDraft] = useState(
    value.mode === "upload"
      ? value.draft
      : {
          sampling_rate_hz: 20000,
          signal_unit: "m/s^2",
          channel_names: ["ch1"],
          tachometer_available: false,
          description: "",
          file: null as File | null,
        },
  );
  const [uploadOperating, setUploadOperating] = useState<OperatingCondition>(
    value.mode === "upload" ? value.operating : DEFAULT_OPERATING,
  );

  useEffect(() => {
    if (value.mode === "reuse") {
      onChange({ mode: "reuse", signalId: reuseDraft });
    } else {
      onChange({
        mode: "upload",
        draft: uploadDraft,
        operating: uploadOperating,
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [value.mode, reuseDraft, uploadDraft, uploadOperating]);

  const selectedSignal = signals.find((s) => s.signal_id === reuseDraft);
  const reuseDisplaySpeed = selectedSignal?.nominal_speed ?? assetSpeed;
  const reuseDisplaySource: "signal" | "asset" | "none" = selectedSignal?.nominal_speed
    ? "signal"
    : assetSpeed
      ? "asset"
      : "none";

  return (
    <section className="space-y-2">
      <SectionHeading
        index="§2"
        title={t("诊断信号")}
        meta="ACQUISITION"
      />
      <div className="flex gap-4 text-[11px] font-mono uppercase tracking-entry">
        <label className="flex items-center gap-1.5 text-ink cursor-pointer">
          <input
            type="radio"
            className="accent-ink"
            checked={value.mode === "reuse"}
            onChange={() => onChange({ mode: "reuse", signalId: reuseDraft })}
          />
          {t("复用")}
        </label>
        <label className="flex items-center gap-1.5 text-ink cursor-pointer">
          <input
            type="radio"
            className="accent-ink"
            checked={value.mode === "upload"}
            onChange={() =>
              onChange({
                mode: "upload",
                draft: uploadDraft,
                operating: uploadOperating,
              })
            }
          />
          {t("上传")}
        </label>
      </div>
      {value.mode === "reuse" ? (
        <>
          <HistoryDropdown
            items={signals.map((s) => ({
              id: s.signal_id,
              title: s.signal_id,
              label: `${s.filename ?? `${s.signal_id.slice(0, 12)}…`} · ${s.nominal_speed ? `${s.nominal_speed.value} ${s.nominal_speed.unit}` : "--"} · fs=${s.sampling_rate_hz}Hz · ${s.duration_sec.toFixed(1)}s`,
            }))}
            value={reuseDraft}
            onSelect={(id) => setReuseDraft(id)}
            placeholder={!filterAssetId ? `— ${t("先选齿轮资产")} —` : `— ${t("选择信号")} —`}
            storageKey="pgd.hiddenSignals"
            disabled={isLoading || !filterAssetId}
          />
          {!filterAssetId && (
            <div className="text-[11px] text-ink-400">
              {language === "en" ? "Tip: previous signals are filtered by gear asset. Select or create a gearbox above first." : "提示: 历史信号按齿轮资产过滤; 请先在上方选 / 新建齿轮."}
            </div>
          )}
          {filterAssetId && (
            <div className="border border-rule bg-paper-deep px-2 py-1.5 text-[11px]">
              <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400 mb-0.5">
                RECORDED SPEED
              </div>
              {reuseDisplaySpeed ? (
                <span className="font-mono text-ink">
                  {reuseDisplaySpeed.value} {reuseDisplaySpeed.unit} @{" "}
                  {reuseDisplaySpeed.member}
                </span>
              ) : (
                <span className="text-flag">
                  {language === "en" ? "Not set (ContextAgent may require speed)" : "未设置 (ContextAgent 可能报缺转速)"}
                </span>
              )}
              {reuseDisplaySource === "asset" && (
                <span className="ml-2 font-mono text-[10px] text-ink-400">
                  (FROM ASSET FALLBACK)
                </span>
              )}
              <div className="mt-0.5 text-ink-400">
                {language === "en" ? "If this acquisition used another speed, upload it as a new operating condition." : "若本次采集转速不同, 改用 UPLOAD 上传新工况."}
              </div>
            </div>
          )}
        </>
      ) : (
        <div className="space-y-2 border border-rule bg-paper-deep p-2.5">
          <label className="block space-y-0.5">
            <FieldLabel>FILE (.mat / .csv / .npz)</FieldLabel>
            <input
              type="file"
              className="w-full text-[11px] text-ink file:mr-2 file:border file:border-rule file:bg-paper-soft file:px-2 file:py-0.5 file:font-mono file:text-[10px] file:uppercase file:tracking-caps file:text-ink"
              accept=".mat,.csv,.npz"
              onChange={(e) =>
                setUploadDraft({
                  ...uploadDraft,
                  file: e.target.files?.[0] ?? null,
                })
              }
            />
            {uploadDraft.file && (
              <span className="font-mono text-[10px] text-ink-400">
                {uploadDraft.file.name} · {(uploadDraft.file.size / 1024).toFixed(0)} KB
              </span>
            )}
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="block space-y-0.5">
              <FieldLabel>fs (Hz)</FieldLabel>
              <input
                type="number"
                className={`${INPUT_CLS} font-mono`}
                value={uploadDraft.sampling_rate_hz}
                onChange={(e) =>
                  setUploadDraft({
                    ...uploadDraft,
                    sampling_rate_hz: Number(e.target.value),
                  })
                }
              />
            </label>
            <label className="block space-y-0.5">
              <FieldLabel>signal_unit</FieldLabel>
              <select
                className={INPUT_CLS}
                value={uploadDraft.signal_unit}
                onChange={(e) =>
                  setUploadDraft({
                    ...uploadDraft,
                    signal_unit: e.target.value,
                  })
                }
              >
                <option value="m/s^2">m/s² ({language === "en" ? "acceleration" : "加速度"})</option>
                <option value="g">g ({language === "en" ? "acceleration" : "加速度"})</option>
                <option value="mm/s">mm/s ({language === "en" ? "velocity" : "速度"})</option>
                <option value="v">V ({language === "en" ? "voltage" : "电压"})</option>
              </select>
            </label>
          </div>
          <label className="block space-y-0.5">
            <FieldLabel>channel_names ({language === "en" ? "comma separated" : "逗号分隔"})</FieldLabel>
            <input
              className={INPUT_CLS}
              value={uploadDraft.channel_names.join(",")}
              onChange={(e) =>
                setUploadDraft({
                  ...uploadDraft,
                  channel_names: e.target.value
                    .split(",")
                    .map((x) => x.trim())
                    .filter(Boolean),
                })
              }
            />
          </label>
          <label className="flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-entry text-ink cursor-pointer">
            <input
              type="checkbox"
              className="accent-ink"
              checked={uploadDraft.tachometer_available}
              onChange={(e) =>
                setUploadDraft({
                  ...uploadDraft,
                  tachometer_available: e.target.checked,
                })
              }
            />
            tachometer_available
          </label>

          <Rule variant="dotted" />
          <div className="font-mono text-[10px] tracking-caps uppercase text-ink-400">
            OPERATING CONDITION
          </div>
          <div className="grid grid-cols-2 gap-2">
            <label className="block space-y-0.5">
              <FieldLabel>rpm</FieldLabel>
              <input
                type="number"
                className={`${INPUT_CLS} font-mono`}
                value={uploadOperating.nominal_speed_rpm}
                onChange={(e) =>
                  setUploadOperating({
                    ...uploadOperating,
                    nominal_speed_rpm: Number(e.target.value),
                  })
                }
              />
            </label>
            <label className="block space-y-0.5">
              <FieldLabel>speed_member</FieldLabel>
              <select
                className={INPUT_CLS}
                value={uploadOperating.nominal_speed_member}
                onChange={(e) =>
                  setUploadOperating({
                    ...uploadOperating,
                    nominal_speed_member: e.target.value as Member,
                  })
                }
              >
                {MEMBERS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>
      )}
    </section>
  );
}
