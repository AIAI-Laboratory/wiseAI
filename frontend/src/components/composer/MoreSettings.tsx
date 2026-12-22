import type { GenerateSettings } from "../../lib/api";
import { Button, Segmented, textareaClass } from "../ui";
import s from "./composer.module.css";

interface Props {
  value: GenerateSettings;
  onChange: (value: GenerateSettings) => void;
}

export function hasMoreChanges(value: GenerateSettings): boolean {
  return value.quality !== "standard" || !!value.avoid.trim();
}

/** CKEY image API options that are not part of the primary generation controls. */
export function MoreSettings({ value, onChange }: Props) {
  return (
    <div className={s.more}>
      <div className={s.moreRow}>
        <div className={s.moreLabel}>
          Quality <span className={s.moreHint}>Maps to the CKEY image quality setting</span>
        </div>
        <Segmented
          label="Quality"
          value={value.quality}
          onChange={(quality) => onChange({ ...value, quality })}
          options={[
            { value: "fast", label: "Fast", title: "Lower output quality" },
            { value: "standard", label: "Standard", title: "Balanced quality and cost" },
            { value: "best", label: "Best", title: "Higher output quality and cost" },
          ]}
        />
      </div>

      <div className={s.moreRow}>
        <div className={s.moreLabel}>
          Avoid <span className={s.moreHint}>Natural-language instruction sent with the prompt</span>
        </div>
        <textarea
          className={textareaClass}
          rows={2}
          maxLength={4000}
          placeholder="e.g. blurry details, extra fingers, watermark"
          value={value.avoid}
          onChange={(event) => onChange({ ...value, avoid: event.target.value })}
        />
      </div>

      {hasMoreChanges(value) && (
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
