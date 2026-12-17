const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2 });

/** "175.00" → "₹175", "99.50" → "₹99.5" style trimmed rupees, keeping paise when non-zero. */
export const formatRupees = (amount: string) => {
    const value = Number(amount);
    if (!Number.isFinite(value)) return `₹${amount}`;
    return rupees.format(amount as `${number}`).replace(/(\.\d)$/, "$10");
};

export const toPaise = (amount: string) => Math.round(Number(amount) * 100);
export const fromPaise = (paise: number) => (paise / 100).toFixed(2);

export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;

const dateBoundary = (value: string, followingDay = false) => {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return undefined;
    const date = new Date(`${value}T00:00:00`);
    if (date.getDate() !== Number(value.slice(8))) return undefined;
    if (followingDay) {
        date.setDate(date.getDate() + 1);
        date.setHours(0, 0, 0, 0);
    }
    const iso = date.toISOString();
    return iso.length === 24 && !iso.startsWith("0000") ? iso : undefined;
};

export const localDateRange = (from: string, to: string) => {
    const start = dateBoundary(from);
    const before = dateBoundary(to, true);
    let error: string | undefined;
    if ((from && !start) || (to && !before)) error = "Enter valid dates.";
    else if (from && to && from > to) error = "The end date must be on or after the start date.";
    return { start, before, error };
};
