import { type RefObject, useState } from "react";
import { Button } from "@/components/base/buttons/button";
import { InlineError } from "@/components/feedback/error-banner";
import { clearBluetoothPrinter, hasBluetoothPrinter, printBluetoothReceipt, supportsBluetoothReceipt } from "@/lib/bluetooth-receipt";

export const BluetoothReceiptButton = ({ receipt }: { receipt: RefObject<HTMLElement | null> }) => {
    const [hasPrinter, setHasPrinter] = useState(hasBluetoothPrinter);
    const [isPrinting, setIsPrinting] = useState(false);
    const [error, setError] = useState<string>();
    const [sent, setSent] = useState(false);

    if (!supportsBluetoothReceipt()) return null;

    const print = async () => {
        if (!receipt.current || isPrinting) return;
        setIsPrinting(true);
        setError(undefined);
        setSent(false);
        try {
            await printBluetoothReceipt(receipt.current);
            setSent(true);
        } catch (error) {
            setError(error instanceof Error ? error.message : "Could not send the bill to the printer.");
        } finally {
            setHasPrinter(hasBluetoothPrinter());
            setIsPrinting(false);
        }
    };

    const changePrinter = () => {
        clearBluetoothPrinter();
        setHasPrinter(false);
        setError(undefined);
        setSent(false);
    };

    return (
        <>
            <Button size="lg" color="secondary" isLoading={isPrinting} onClick={print}>Print via Bluetooth (58 mm)</Button>
            {hasPrinter && <Button size="sm" color="link-gray" isDisabled={isPrinting} onClick={changePrinter}>Change Bluetooth printer</Button>}
            <InlineError message={error} />
            {sent && <p role="status" className="text-sm text-tertiary">Sent to the Bluetooth printer.</p>}
        </>
    );
};
