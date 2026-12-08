const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", minimumFractionDigits: 0, maximumFractionDigits: 2 });

/** "175.00" → "₹175", "99.50" → "₹99.5" style trimmed rupees, keeping paise when non-zero. */
export const formatRupees = (amount: string) => {
    const value = Number(amount);
    if (!Number.isFinite(value)) return `₹${amount}`;
    return value % 1 === 0 ? rupees.format(value) : rupees.format(value).replace(/(\.\d)$/, "$10");
};

/** "40.50" → 4050. Sums are done in whole paise to avoid rounding errors. */
export const toPaise = (amount: string) => Math.round(Number(amount) * 100);
export const fromPaise = (paise: number) => (paise / 100).toFixed(2);

export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? "" : "s"}`;
