import { useState } from "react";
import { Download01, Edit01, FileDownload02, Plus, XClose } from "@untitledui/icons";
import { Heading as AriaHeading } from "react-aria-components";
import { Dialog, Modal, ModalOverlay } from "@/components/application/modals/modal";
import { Button } from "@/components/base/buttons/button";
import { CloseButton } from "@/components/base/buttons/close-button";
import { FileTrigger } from "@/components/base/file-upload-trigger/file-upload-trigger";
import { Input } from "@/components/base/input/input";
import { InlineError } from "@/components/feedback/error-banner";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";
import type { MenuItem } from "@/lib/api";
import { plural } from "@/lib/format";
import {
    type EditableCsv,
    PORTION_PRESETS,
    addPortions,
    downloadCsv,
    downloadTemplate,
    initialPortions,
    openCsv,
    rememberPortions,
    withPortions,
} from "@/lib/menu-items-csv";

interface TemplateBuilderProps {
    /** Items already on the menu: their portions are pre-selected. */
    items?: MenuItem[];
    /** Portions are remembered per menu. */
    menuId?: number;
    onDownloaded?: () => void;
}

/**
 * Pick any portion sizes (Half, 30 ml, 1 L…) and download a CSV template with one price column for each,
 * or open an existing CSV and change its portion columns while keeping its rows.
 */
export const TemplateBuilder = ({ items = [], menuId, onDownloaded }: TemplateBuilderProps) => {
    const [portions, setPortions] = useState(() => initialPortions(items, menuId));
    const [file, setFile] = useState<EditableCsv>();
    const [fileError, setFileError] = useState<string>();
    const [draft, setDraft] = useState("");

    // Commas separate several portions: "30 ml, 60 ml".
    const withDraft = addPortions(portions, draft.split(","));

    const addDraft = () => {
        setPortions(withDraft);
        setDraft("");
    };

    const edited = file && withPortions(file, withDraft);

    const openFile = async (selected?: File) => {
        if (!selected) return;
        setFileError(undefined);
        try {
            const opened = openCsv(selected.name, await selected.text());
            setFile(opened);
            setPortions(opened.portions);
            setDraft("");
        } catch (err) {
            setFileError(`${selected.name}: ${(err as Error).message}`);
        }
    };

    const closeFile = () => {
        setFile(undefined);
        setPortions(initialPortions(items, menuId));
        setDraft("");
    };

    const download = () => {
        addDraft();
        rememberPortions(withDraft, menuId);
        if (file && edited) downloadCsv(file.fileName, edited.csv);
        else downloadTemplate(withDraft);
        onDownloaded?.();
    };

    return (
        <div className="flex flex-col gap-4">
            {file ? (
                <div className="flex items-center justify-between gap-3 rounded-lg bg-primary px-3 py-2.5 ring-1 ring-primary ring-inset">
                    <div className="min-w-0">
                        <p className="truncate text-sm font-semibold text-secondary">Editing {file.fileName}</p>
                        <p className="text-sm text-tertiary">{plural(file.cells.length - 1, "item row")} in this file</p>
                    </div>
                    <Button size="sm" color="link-gray" onClick={closeFile}>
                        Close file
                    </Button>
                </div>
            ) : (
                <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm text-tertiary">Already have a CSV? Add columns to it.</p>
                    <FileTrigger acceptedFileTypes={[".csv", "text/csv"]} onSelect={(files) => void openFile(files?.[0])}>
                        <Button size="sm" color="secondary" iconLeading={Edit01}>
                            Edit existing CSV
                        </Button>
                    </FileTrigger>
                </div>
            )}
            <InlineError message={fileError} />

            <div className="flex flex-col gap-2">
                <p className="text-sm font-medium text-secondary">{file ? "Portions in this file" : "Portions in the template"}</p>
                {portions.length === 0 && <p className="text-sm text-tertiary">None yet. Add at least one below.</p>}
                <ul className="flex flex-wrap gap-1.5">
                    {portions.map((p) => (
                        <li
                            key={p}
                            className="inline-flex max-w-full items-center gap-1 rounded-md bg-primary py-1 pr-1 pl-2.5 text-sm font-medium text-secondary ring-1 ring-primary ring-inset"
                        >
                            <span className="truncate">{p}</span>
                            <button
                                type="button"
                                aria-label={`Remove ${p}`}
                                onClick={() => setPortions((all) => all.filter((x) => x !== p))}
                                className="rounded p-1 text-fg-quaternary transition duration-100 ease-linear hover:bg-primary_hover hover:text-fg-quaternary_hover"
                            >
                                <XClose className="size-3.5" aria-hidden="true" />
                            </button>
                        </li>
                    ))}
                </ul>
            </div>

            <div className="flex items-start gap-2">
                <Input
                    size="sm"
                    aria-label="Add a portion"
                    placeholder="Add your own, e.g. 30 ml, 1 L"
                    value={draft}
                    onChange={setDraft}
                    onKeyDown={(e) => {
                        if (e.key === "Enter") {
                            e.preventDefault();
                            addDraft();
                        }
                    }}
                    className="flex-1"
                />
                <Button size="sm" color="secondary" iconLeading={Plus} isDisabled={!draft.trim()} onClick={addDraft}>
                    Add
                </Button>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-sm text-tertiary">{file ? "Add a set:" : "Use a set:"}</span>
                {PORTION_PRESETS.map((preset) => (
                    <button
                        key={preset.name}
                        type="button"
                        title={preset.portions.join(", ")}
                        onClick={() => setPortions(file ? addPortions(portions, preset.portions) : preset.portions)}
                        className="rounded-md bg-primary px-2 py-1 text-xs font-medium text-secondary ring-1 ring-primary transition duration-100 ease-linear ring-inset hover:bg-primary_hover"
                    >
                        {preset.name}
                    </button>
                ))}
            </div>

            {edited && edited.removedPrices > 0 && (
                <p className="text-sm text-warning-primary">
                    The new file will leave out {plural(edited.removedPrices, "price")} from the portions you removed. Add the portion again to keep them.
                </p>
            )}

            <Button size="md" iconLeading={Download01} isDisabled={withDraft.length === 0} onClick={download} className="self-start">
                {file ? "Download updated CSV" : "Download template"}
            </Button>
        </div>
    );
};

interface TemplateModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    items?: MenuItem[];
    menuId?: number;
}

export const TemplateModal = ({ isOpen, onOpenChange, items, menuId }: TemplateModalProps) => (
    <ModalOverlay isOpen={isOpen} onOpenChange={onOpenChange} isDismissable>
        <Modal className="sm:max-w-lg">
            <Dialog>
                <div className="flex w-full flex-col gap-5 p-4 pt-5 sm:p-6">
                    <div className="relative flex flex-col gap-4">
                        <FeaturedIcon icon={FileDownload02} color="brand" theme="light" size="lg" />
                        <div className="flex flex-col gap-0.5">
                            <AriaHeading slot="title" className="text-md font-semibold text-primary">
                                Create or edit a CSV
                            </AriaHeading>
                            <p className="text-sm text-tertiary">Choose the portion sizes you sell. Each one becomes a price column in the file.</p>
                        </div>
                        <CloseButton onPress={() => onOpenChange(false)} className="absolute -top-2 -right-1" />
                    </div>
                    <TemplateBuilder items={items} menuId={menuId} onDownloaded={() => onOpenChange(false)} />
                </div>
            </Dialog>
        </Modal>
    </ModalOverlay>
);
