import { ChevronRight, FileLock2, FileUp, Settings } from "lucide-react";
import { motion } from "motion/react";
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { gentle } from "../motion";
import { shortcut } from "../platform";
import { nameModelReady, ocrReady } from "../review";
import type { AppStatus, ChoiceStatus, OpenOptions } from "../types";
import { Button } from "./Button";
import { SegmentedControl } from "./SegmentedControl";
import { Switch } from "./Switch";

interface HomeProps {
  status: AppStatus | null;
  options: OpenOptions;
  busy: boolean;
  /** A file is being dragged over the window. */
  dragging: boolean;
  onOptions: (options: OpenOptions) => void;
  onOpen: () => void;
  onOpenReview: () => void;
  onModels: () => void;
  onSettings: () => void;
}

/** The window with no document: open one, and choose how it is scanned. */
export function Home({
  status,
  options,
  busy,
  dragging,
  onOptions,
  onOpen,
  onOpenReview,
  onModels,
  onSettings,
}: HomeProps) {
  const languages = status?.languages ?? [];
  const models = status?.names.models ?? [];
  const modelAvailable = models.some((model) => model.state === "ready");
  const modelOn = options.use_model && status !== null && nameModelReady(status.names, options.name_model);
  const ocrAvailable = status?.ocr.engines.some((engine) => engine.state === "ready") ?? false;
  const ocrOn = options.use_ocr && status !== null && ocrReady(status.ocr, options.ocr_engine);
  return (
    <motion.main
      className="home"
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={gentle}
    >
      <header className="home-header">
        <div className="home-icon" aria-hidden>
          <FileLock2 size={26} strokeWidth={1.5} />
        </div>
        <div>
          <h1>Anonymizer</h1>
          <p>Find personal data in a PDF or an image, decide what goes, and save a redacted copy.</p>
        </div>
      </header>

      <div className="home-columns">
        <section className="home-start" aria-label="Open">
          <div className="drop-zone" data-dragging={dragging}>
            <FileUp size={28} strokeWidth={1.5} aria-hidden />
            <p className="drop-zone-title">{dragging ? "Drop to open" : "Drop a PDF or an image here"}</p>
            <Button variant="primary" disabled={busy} onClick={onOpen}>
              Open Document…
            </Button>
            <p className="drop-zone-hint">
              <kbd>{shortcut("O")}</kbd>
            </p>
          </div>
          <Button disabled={busy} onClick={onOpenReview}>
            Continue a Saved Review… <kbd>{shortcut("O", { shift: true })}</kbd>
          </Button>
        </section>

        <section className="options" aria-label="Detection">
          <h2 className="options-title">Detection</h2>
          <div className="options-card">
            <OptionRow label="Language" note={languageNote(options.language)} stacked>
              <SegmentedControl
                name="language"
                value={options.language ?? "all"}
                onChange={(value) => onOptions({ ...options, language: value === "all" ? null : value })}
                segments={[
                  { value: "auto", label: "Auto" },
                  { value: "all", label: "All" },
                  ...languages.map((language) => ({ value: language.code, label: language.name })),
                ]}
              />
            </OptionRow>
            <OptionRow label="Names and addresses" note={modelNote(status, modelAvailable)}>
              <Switch
                checked={modelOn}
                disabled={!modelAvailable}
                tone="setting"
                label="Find names and addresses with a model"
                onChange={(checked) => onOptions({ ...options, use_model: checked })}
              />
            </OptionRow>
            {models.length > 1 && (modelOn || !modelAvailable) && (
              <Choices
                label="Name model"
                group="name-model"
                choices={models}
                chosen={options.name_model}
                onChoose={(name) => onOptions({ ...options, name_model: name })}
              />
            )}
            <OptionRow label="Scanned pages" note={ocrNote(status, ocrAvailable)}>
              <Switch
                checked={ocrOn}
                disabled={!ocrAvailable}
                tone="setting"
                label="Read scanned pages with OCR"
                onChange={(checked) => onOptions({ ...options, use_ocr: checked })}
              />
            </OptionRow>
            {status && (ocrOn || !ocrAvailable) && (
              <Choices
                label="OCR engine"
                group="ocr-engine"
                choices={status.ocr.engines}
                chosen={options.ocr_engine}
                onChoose={(name) => onOptions({ ...options, ocr_engine: name })}
              />
            )}
            <OptionRow label="Mark repeats" note="Also marks every other place the found text appears.">
              <Switch
                checked={options.propagate}
                tone="setting"
                label="Mark every repeat of text that was found"
                onChange={(checked) => onOptions({ ...options, propagate: checked })}
              />
            </OptionRow>
          </div>
          <div className="options-links">
            <Button variant="plain" onClick={onModels}>
              Manage Models…
            </Button>
            <Button variant="plain" icon={<Settings size={15} />} onClick={onSettings}>
              Settings…
            </Button>
          </div>
        </section>
      </div>

      <footer className="home-footer">
        {status ? `Version ${status.version}` : ""}
        <span aria-hidden>·</span>
        <span>
          Shortcuts: <kbd>?</kbd>
        </span>
      </footer>
    </motion.main>
  );
}

function languageNote(language: string | null): string {
  if (language === "auto") return "Recognised from the text. When unclear, every language's rules run.";
  if (language === null) return "Every language's rules run. Choosing one gives fewer false alarms.";
  return "This language's rules, and those for email, IBAN, cards and links.";
}

interface OptionRowProps {
  label: string;
  note: ReactNode;
  /** The control under the text, for one too wide to sit beside it. */
  stacked?: boolean;
  children: ReactNode;
}

/** A labelled option with a note under its label and its control on the right, or below. */
export function OptionRow({ label, note, stacked = false, children }: OptionRowProps) {
  return (
    <div className="option-row" data-stacked={stacked}>
      <div className="option-text">
        <span className="option-label">{label}</span>
        <span className="option-note">{note}</span>
      </div>
      <div className="option-control">{children}</div>
    </div>
  );
}

/** What OCR does here; when no engine can read, the engines below say what each needs. */
function ocrNote(status: AppStatus | null, available: boolean): ReactNode {
  if (status === null) return "Checking…";
  return available
    ? "Reads scans and images, so they are checked and redacted too."
    : "No OCR engine is ready. Each one below says what it needs.";
}

interface ChoicesProps {
  /** Names the group for assistive technology. */
  label: string;
  /** The radio group's form name. */
  group: string;
  choices: ChoiceStatus[];
  chosen: string;
  onChoose: (name: string) => void;
}

/** Up to this many choices are listed at once; more fold under a row naming the chosen one. */
const CHOICES_SHOWN = 3;

/** OCR engines or name models to choose from: listed when few, folded into a scrolling list when many. */
function Choices(props: ChoicesProps) {
  if (props.choices.length <= CHOICES_SHOWN) {
    return (
      <div className="option-choices">
        <ChoiceList {...props} />
      </div>
    );
  }
  return <FoldedChoices {...props} />;
}

/** The chosen one's name; opened, every choice in a list of limited height, at the chosen one. */
function FoldedChoices(props: ChoicesProps) {
  const { label, choices, chosen } = props;
  const [open, setOpen] = useState(false);
  const listId = useId();
  const scrollRef = useRef<HTMLDivElement>(null);
  const current = choices.find((choice) => choice.name === chosen && choice.state === "ready");

  useEffect(() => {
    const list = scrollRef.current;
    const checked = list?.querySelector("input:checked")?.closest("label");
    if (!open || !list || !checked) return;
    // Only the list moves; scrollIntoView would move the home screen too.
    list.scrollTop += checked.getBoundingClientRect().top - list.getBoundingClientRect().top - list.clientHeight / 3;
  }, [open]);

  return (
    <div className="option-choices">
      <button
        type="button"
        className="choices-toggle"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen(!open)}
      >
        <ChevronRight size={14} aria-hidden />
        <span className="choices-toggle-label">{label}</span>
        <span className="choices-toggle-value">{current?.title ?? `Show all ${choices.length}`}</span>
      </button>
      <div id={listId} ref={scrollRef} className="choices-scroll" hidden={!open}>
        <ChoiceList {...props} />
      </div>
    </div>
  );
}

/** Each choice with what it is for; one that cannot run says why. */
function ChoiceList({ label, group, choices, chosen, onChoose }: ChoicesProps) {
  return (
    <div className="choices-list" role="radiogroup" aria-label={label}>
      {choices.map((choice) => {
        const ready = choice.state === "ready";
        return (
          <label key={choice.name} className="option-choice" data-disabled={!ready}>
            <input
              type="radio"
              name={group}
              value={choice.name}
              checked={ready && choice.name === chosen}
              disabled={!ready}
              onChange={() => onChoose(choice.name)}
            />
            <span className="option-text">
              <span className="option-label">{choice.title}</span>
              <span className="option-note">{choice.description}</span>
              {!ready && <span className="option-note">{choiceReason(choice)}</span>}
            </span>
          </label>
        );
      })}
    </div>
  );
}

const FILES_MISSING = "Not downloaded yet. Download it in Manage Models.";

/** Why an engine or a model cannot run yet, and what to do about it. */
function choiceReason(choice: ChoiceStatus): ReactNode {
  return choice.state === "not_installed" ? (
    <>
      Not installed. Install it with <code>{choice.install_command}</code>.
    </>
  ) : (
    FILES_MISSING
  );
}

/**
 * What the name model can do here, or how to make it available. With several models, the
 * list below says what each needs; with one, the note says it.
 */
function modelNote(status: AppStatus | null, available: boolean): ReactNode {
  if (status === null) return "Checking…";
  if (available) return "Finds the names and addresses rules miss. Opening takes longer.";
  const [first, ...others] = status.names.models;
  if (first === undefined) return "No name model is in the catalog.";
  return others.length > 0 ? "No name model is ready. Each one below says what it needs." : choiceReason(first);
}
