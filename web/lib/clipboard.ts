export type CopyStatus = "idle" | "copied" | "error";

type ClipboardWriter = {
    writeText: (text: string) => Promise<void>;
};

export async function copyTextToClipboard(
    value: string,
    clipboard?: ClipboardWriter | null
): Promise<boolean> {
    const target =
        clipboard === undefined
            ? typeof navigator !== "undefined"
                ? navigator.clipboard
                : undefined
            : clipboard;

    if (!target || typeof target.writeText !== "function") {
        return false;
    }

    try {
        await target.writeText(value);
        return true;
    } catch {
        return false;
    }
}