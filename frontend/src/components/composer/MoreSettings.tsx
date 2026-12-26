import type { GenerateSettings } from "../../lib/api";
import { Button, Segmented, textareaClass } from "../ui";
import s from "./composer.module.css";

/** True when anything under More differs from the defaults (shown as a dot on the button). */
export function hasAdvancedChanges(v: GenerateSettings): boolean {
  const avoid = v.avoid ?? v.advanced?.negative ?? "";
  return v.quality !== "standard" || !!avoid.trim();
}

interface Props {
  value: GenerateSettings;
  onChange: (v: GenerateSettings) => void;
}

/** Optional generation settings supported across API providers. */
export function MoreSettings({ value, onChange }: Props) {
  const avoid = value.avoid ?? value.advanced?.negative ?? "";

  return (
    <div className={s.more}>
      <div className={s.moreRow}>
        <div className={s.moreLabel}>
          Quality <span className={s.moreHint}>Mapped to provider low / medium / high</span>
        </div>
        <Segmented
          label="Quality"
          value={value.quality}
          onChange={(quality) => onChange({ ...value, quality })}
          options={[
            { value: "fast", label: "Fast", title: "Low quality / faster" },
            { value: "standard", label: "Standard", title: "Balanced quality" },
            { value: "best", label: "Best", title: "High quality" },
          ]}
        />
      </div>

      <div className={s.moreRow}>
        <div className={s.moreLabel}>
          Avoid <span className={s.moreHint}>Appended to the prompt as things to avoid</span>
        </div>
        <textarea
          className={textareaClass}
          rows={2}
          placeholder="e.g. blurry, extra fingers, watermark"
          value={avoid}
          onChange={(e) => onChange({ ...value, avoid: e.target.value })}
        />
      </div>

      {hasAdvancedChanges(value) && (
        <Button
          size="sm"
          variant="ghost"
          className={s.reset}
          onClick={() => onChange({ ...value, quality: "standard", avoid: "" })}
        >
          Reset to defaults
        </Button>
      )}
    </div>
  );
}
