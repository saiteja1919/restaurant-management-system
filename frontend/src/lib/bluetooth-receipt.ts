interface PrinterPort {
    open(options: { baudRate: number }): Promise<void>;
    writable: WritableStream<Uint8Array> | null;
    close(): Promise<void>;
}

type SerialNavigator = Navigator & {
    serial?: {
        requestPort(options: { filters: { bluetoothServiceClassId: number }[] }): Promise<PrinterPort>;
    };
};

const getSerial = () => typeof navigator === "undefined" ? undefined : (navigator as SerialNavigator).serial;
const SERIAL_PORT_PROFILE = 0x1101;
// A 58 mm roll has a 48 mm printable area on common 203 dpi receipt printers.
const PRINT_WIDTH = 384;
const PADDING = 8;
const LINE_HEIGHT = 32;
const TEXT_WIDTH = PRINT_WIDTH - PADDING * 2;

let selectedPrinter: PrinterPort | undefined;
let printing = false;

export const supportsBluetoothReceipt = () => !!getSerial();
export const hasBluetoothPrinter = () => !!selectedPrinter;
export const clearBluetoothPrinter = () => { selectedPrinter = undefined; };

const wrapText = (ctx: CanvasRenderingContext2D, text: string, maxWidth: number) => {
    const lines: string[] = [];
    let line = "";
    const fits = (value: string) => ctx.measureText(value).width <= maxWidth;
    for (const word of text.trim().split(/\s+/)) {
        const next = line ? `${line} ${word}` : word;
        if (fits(next)) {
            line = next;
            continue;
        }
        if (line) lines.push(line);
        line = "";
        if (fits(word)) {
            line = word;
            continue;
        }
        for (const { segment } of new Intl.Segmenter().segment(word)) {
            if (line && !fits(line + segment)) {
                lines.push(line);
                line = "";
            }
            line += segment;
        }
    }
    if (line) lines.push(line);
    return lines;
};

// Render text to printer dots so names and currency symbols use the phone's fonts.
function* receiptCommands(receipt: HTMLElement) {
    const canvas = document.createElement("canvas");
    canvas.width = PRINT_WIDTH;
    canvas.height = LINE_HEIGHT;
    const ctx = canvas.getContext("2d", { willReadFrequently: true });
    if (!ctx) throw new Error("Could not prepare the bill for printing.");
    ctx.textBaseline = "middle";

    const rasterLine = (left: string, right = "", centered = false) => {
        ctx.fillStyle = "#fff";
        ctx.fillRect(0, 0, PRINT_WIDTH, LINE_HEIGHT);
        ctx.fillStyle = "#000";
        ctx.textAlign = centered ? "center" : "left";
        ctx.fillText(left, centered ? PRINT_WIDTH / 2 : PADDING, LINE_HEIGHT / 2, TEXT_WIDTH);
        if (right) {
            ctx.textAlign = "right";
            ctx.fillText(right, PRINT_WIDTH - PADDING, LINE_HEIGHT / 2, TEXT_WIDTH);
        }
        const { data } = ctx.getImageData(0, 0, PRINT_WIDTH, LINE_HEIGHT);
        const bytesPerRow = PRINT_WIDTH / 8;
        // ESC/POS GS v 0 raster command with the width in bytes and the height in dots.
        const packet = new Uint8Array(8 + bytesPerRow * LINE_HEIGHT);
        packet.set([0x1d, 0x76, 0x30, 0, bytesPerRow, 0, LINE_HEIGHT, 0]);
        for (let pixel = 0; pixel < PRINT_WIDTH * LINE_HEIGHT; pixel++) {
            if (data[pixel * 4] < 170) packet[8 + (pixel >> 3)] |= 0x80 >> (pixel & 7);
        }
        return packet;
    };

    const header = receipt.querySelector("[data-thermal-header]");
    const items = receipt.querySelector("[data-thermal-items]");
    const totals = receipt.querySelector("[data-thermal-totals]");
    if (!header || !items || !totals) throw new Error("Could not find the finalized bill to print.");

    yield Uint8Array.of(0x1b, 0x40);
    ctx.font = "22px sans-serif";
    for (const field of header.children) {
        if (!(field instanceof HTMLElement) || field.classList.contains("receipt-screen-only")) continue;
        for (const text of field.innerText.split(/\n+/)) {
            for (const line of wrapText(ctx, text, TEXT_WIDTH)) yield rasterLine(line, "", true);
        }
    }

    for (const section of [items, totals]) {
        yield rasterLine("────────────────────────");
        for (const row of section.children) {
            const left = row.children[0];
            const right = row.children[1];
            if (!(left instanceof HTMLElement)) continue;
            ctx.font = row === totals.lastElementChild ? "bold 22px sans-serif" : "22px sans-serif";
            const lines = left.innerText.split(/\n+/).flatMap((text) => wrapText(ctx, text, TEXT_WIDTH));
            const amount = right instanceof HTMLElement ? right.innerText.trim() : "";
            const last = lines.pop() ?? "";
            for (const line of lines) yield rasterLine(line);
            if (amount && ctx.measureText(last).width + ctx.measureText(amount).width + PADDING > TEXT_WIDTH) {
                yield rasterLine(last);
                yield rasterLine("", amount);
            } else {
                yield rasterLine(last, amount);
            }
        }
    }
    yield Uint8Array.of(0x1b, 0x64, 3);
}

export const printBluetoothReceipt = async (receipt: HTMLElement) => {
    if (printing) throw new Error("Wait for the current Bluetooth print job to finish.");
    const serial = getSerial();
    if (!serial) throw new Error("Direct Bluetooth printing requires Chrome on a supported device.");
    printing = true;
    try {
        if (!selectedPrinter) {
            try {
                selectedPrinter = await serial.requestPort({ filters: [{ bluetoothServiceClassId: SERIAL_PORT_PROFILE }] });
            } catch (error) {
                if (error instanceof DOMException && error.name === "NotFoundError") {
                    throw new Error("No printer selected. Pair your 58 mm printer in Bluetooth settings, then try again.");
                }
                throw new Error("Chrome could not open the printer picker. Check this site's serial port permissions.");
            }
        }
        const port = selectedPrinter;
        const commands = Array.from(receiptCommands(receipt));
        try {
            await port.open({ baudRate: 9600 });
        } catch {
            throw new Error("Could not connect to the printer. Check that it is on and available, or choose it again.");
        }
        try {
            const writer = port.writable?.getWriter();
            if (!writer) throw new Error("Printer stream unavailable.");
            try {
                for (const command of commands) {
                    await writer.write(command);
                    // Pace raster rows for thermal printers with small input buffers.
                    if (command.length > 8) await new Promise((resolve) => setTimeout(resolve, 60));
                }
                await writer.close();
            } finally {
                writer.releaseLock();
            }
        } catch {
            throw new Error("Printing was interrupted. Check the paper before you print again.");
        } finally {
            await port.close().catch(() => {});
        }
    } finally {
        printing = false;
    }
};
