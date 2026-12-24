import { type KeyboardEvent, type PointerEvent, useState } from "react";
import { Clock } from "@untitledui/icons";
import { Dialog, DialogTrigger, Popover } from "react-aria-components";
import { Button } from "@/components/base/buttons/button";
import { Input } from "@/components/base/input/input";
import { NativeSelect } from "@/components/base/select/select-native";
import { cx } from "@/utils/cx";

type ClockPart = "hour" | "minute";
const periods = ["AM", "PM"] as const;
type Period = (typeof periods)[number];

export interface TimePickerValue {
    time: string;
    period: Period | "";
}

const pad = (value: number) => String(value).padStart(2, "0");
const faceLabels = Array.from({ length: 12 }, (_, index) => index);

const normalizeTime = (value: string): string | undefined => {
    const match = /^(0?[1-9]|1[0-2]):?([0-5]\d)$/.exec(value.trim());
    return match ? `${Number(match[1])}:${match[2]}` : undefined;
};

export const to24HourTime = ({ time, period }: TimePickerValue): string | undefined => {
    const normalized = normalizeTime(time);
    if (!normalized || !period) return undefined;
    const [hour, minute] = normalized.split(":");
    return `${pad((Number(hour) % 12) + (period === "PM" ? 12 : 0))}:${minute}`;
};

export const from24HourTime = (value: string): TimePickerValue => {
    const [hour, minute] = value.split(":").map(Number);
    return { time: `${hour % 12 || 12}:${pad(minute)}`, period: hour >= 12 ? "PM" : "AM" };
};

const clockPosition = (tick: number, ticks: number) => {
    const angle = (tick / ticks) * 2 * Math.PI;
    return { left: `${50 + 38 * Math.sin(angle)}%`, top: `${50 - 38 * Math.cos(angle)}%` };
};

interface ClockFaceProps {
    part: ClockPart;
    value: number | undefined;
    onChange: (value: number) => void;
    onConfirm: () => void;
}

const ClockFace = ({ part, value, onChange, onConfirm }: ClockFaceProps) => {
    const isHour = part === "hour";
    const ticks = isHour ? 12 : 60;
    const sliderValue = isHour ? value || 12 : (value ?? 0);

    const selectOnFace = (event: PointerEvent<HTMLDivElement>) => {
        if (event.button !== 0) return;
        const { left, top, width, height } = event.currentTarget.getBoundingClientRect();
        const x = event.clientX - (left + width / 2);
        const y = event.clientY - (top + height / 2);
        if (Math.hypot(x, y) < 12) return;
        const angle = Math.atan2(x, -y);
        const tick = Math.round((angle / (2 * Math.PI)) * ticks);
        onChange((tick + ticks) % ticks);
        onConfirm();
    };

    const handleKey = (event: KeyboardEvent<HTMLDivElement>) => {
        switch (event.key) {
            case "ArrowRight":
            case "ArrowUp":
                onChange(((value ?? 0) + 1) % ticks);
                break;
            case "ArrowLeft":
            case "ArrowDown":
                onChange(((value ?? 0) + ticks - 1) % ticks);
                break;
            case "Home":
                onChange(isHour ? 1 : 0);
                break;
            case "End":
                onChange(isHour ? 0 : 59);
                break;
            case "Enter":
            case " ":
                onChange(value ?? 0);
                onConfirm();
                break;
            default:
                return;
        }
        event.preventDefault();
    };

    return (
        <div
            role="slider"
            aria-label={isHour ? "Hour on clock face" : "Minute on clock face"}
            aria-valuemin={isHour ? 1 : 0}
            aria-valuemax={isHour ? 12 : 59}
            aria-valuenow={sliderValue}
            aria-valuetext={value === undefined ? "Unselected" : String(sliderValue)}
            tabIndex={0}
            onPointerDown={selectOnFace}
            onKeyDown={handleKey}
            className="bg-secondary_subtle relative mx-auto aspect-square w-full max-w-56 cursor-pointer touch-manipulation rounded-full ring-1 ring-secondary outline-focus-ring select-none focus-visible:outline-2 focus-visible:outline-offset-2"
        >
            {value !== undefined && (
                <>
                    <span
                        aria-hidden="true"
                        className="pointer-events-none absolute bottom-1/2 left-1/2 h-[38%] w-px origin-bottom bg-brand-solid"
                        style={{ transform: `translateX(-50%) rotate(${(value / ticks) * 360}deg)` }}
                    />
                    <span
                        aria-hidden="true"
                        className={cx(
                            "pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 rounded-full bg-brand-solid",
                            isHour || value % 5 === 0 ? "size-8" : "size-2.5",
                        )}
                        style={clockPosition(value, ticks)}
                    />
                </>
            )}
            <span
                aria-hidden="true"
                className="pointer-events-none absolute top-1/2 left-1/2 size-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-brand-solid"
            />
            {faceLabels.map((index) => {
                const tick = isHour ? index : index * 5;
                return (
                    <span
                        key={index}
                        aria-hidden="true"
                        className={cx(
                            "pointer-events-none absolute -translate-x-1/2 -translate-y-1/2 text-sm font-medium tabular-nums",
                            tick === value ? "text-white" : "text-primary",
                        )}
                        style={clockPosition(tick, ticks)}
                    >
                        {isHour ? tick || 12 : pad(tick)}
                    </span>
                );
            })}
        </div>
    );
};

interface TimePickerProps {
    label: string;
    value: TimePickerValue;
    onChange: (value: TimePickerValue) => void;
    isDisabled?: boolean;
}

export const TimePicker = ({ label, value, onChange, isDisabled }: TimePickerProps) => {
    const [hour, setHour] = useState<number>();
    const [minute, setMinute] = useState<number>();
    const [clockPeriod, setClockPeriod] = useState<TimePickerValue["period"]>("");
    const [part, setPart] = useState<ClockPart>("hour");
    const [touched, setTouched] = useState(false);
    const normalized = normalizeTime(value.time);
    const isInvalid = touched && !!value.time && !normalized;

    const prepareClock = () => {
        if (normalized) {
            const [hours, minutes] = normalized.split(":").map(Number);
            setHour(hours % 12);
            setMinute(minutes);
        } else {
            setHour(undefined);
            setMinute(undefined);
        }
        setClockPeriod(value.period);
        setPart("hour");
    };

    return (
        <div className="grid grid-cols-[minmax(0,1fr)_6.5rem_auto] items-start gap-2">
            <Input
                className="min-w-0"
                label={label}
                value={value.time}
                onChange={(time) => onChange({ ...value, time })}
                onBlur={() => {
                    setTouched(true);
                    if (normalized && normalized !== value.time) onChange({ ...value, time: normalized });
                }}
                placeholder="9:15"
                maxLength={5}
                inputMode="numeric"
                autoComplete="off"
                isRequired
                isDisabled={isDisabled}
                isInvalid={isInvalid}
                hint={isInvalid ? "Enter a time such as 915 or 9:15." : undefined}
                hideRequiredIndicator
            />
            <NativeSelect
                label="AM/PM"
                aria-label="AM or PM"
                required
                value={value.period}
                options={[{ value: "", label: "Select" }, ...periods.map((period) => ({ value: period, label: period }))]}
                onChange={(event) => {
                    const period = event.currentTarget.value;
                    if (period === "" || period === "AM" || period === "PM") onChange({ ...value, period });
                }}
                disabled={isDisabled}
            />
            <DialogTrigger
                onOpenChange={(open) => {
                    if (open) prepareClock();
                }}
            >
                <Button
                    type="button"
                    color="secondary"
                    size="md"
                    className="mt-6.5"
                    iconLeading={Clock}
                    aria-label={`Open clock picker for ${label.toLowerCase()}`}
                    isDisabled={isDisabled}
                />
                <Popover
                    placement="bottom end"
                    offset={8}
                    className="z-[60] w-[min(18rem,calc(100vw_-_1.5rem))] rounded-xl bg-primary shadow-xl ring-1 ring-secondary"
                >
                    <Dialog aria-label={`Clock picker for ${label.toLowerCase()}`} className="space-y-3 p-4 outline-hidden">
                        {({ close }) => (
                            <>
                                <div className="flex items-center justify-between gap-2">
                                    <div className="flex items-center gap-1 tabular-nums">
                                        <Button
                                            type="button"
                                            color={part === "hour" ? "primary" : "secondary"}
                                            size="sm"
                                            aria-label="Choose hour"
                                            aria-pressed={part === "hour"}
                                            onPress={() => setPart("hour")}
                                        >
                                            {hour === undefined ? "--" : pad(hour || 12)}
                                        </Button>
                                        <span aria-hidden="true">:</span>
                                        <Button
                                            type="button"
                                            color={part === "minute" ? "primary" : "secondary"}
                                            size="sm"
                                            aria-label="Choose minute"
                                            aria-pressed={part === "minute"}
                                            onPress={() => setPart("minute")}
                                        >
                                            {minute === undefined ? "--" : pad(minute)}
                                        </Button>
                                    </div>
                                    <div className="flex gap-1" aria-label="AM or PM" role="group">
                                        {periods.map((option) => (
                                            <Button
                                                key={option}
                                                type="button"
                                                color={clockPeriod === option ? "primary" : "secondary"}
                                                size="sm"
                                                aria-pressed={clockPeriod === option}
                                                onPress={() => setClockPeriod(option)}
                                            >
                                                {option}
                                            </Button>
                                        ))}
                                    </div>
                                </div>
                                <p className="text-center text-xs text-tertiary" aria-live="polite">
                                    {part === "hour" ? "Choose an hour" : "Choose a minute"}
                                </p>
                                <ClockFace
                                    part={part}
                                    value={part === "hour" ? hour : minute}
                                    onChange={part === "hour" ? setHour : setMinute}
                                    onConfirm={() => setPart("minute")}
                                />
                                <div className="flex justify-end gap-2">
                                    <Button type="button" size="sm" color="secondary" onPress={close}>
                                        Cancel
                                    </Button>
                                    <Button
                                        type="button"
                                        size="sm"
                                        isDisabled={hour === undefined || minute === undefined || !clockPeriod}
                                        onPress={() => {
                                            if (hour === undefined || minute === undefined || !clockPeriod) return;
                                            onChange({ time: `${hour || 12}:${pad(minute)}`, period: clockPeriod });
                                            close();
                                        }}
                                    >
                                        Set time
                                    </Button>
                                </div>
                            </>
                        )}
                    </Dialog>
                </Popover>
            </DialogTrigger>
        </div>
    );
};
