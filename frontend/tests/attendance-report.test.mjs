import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { fileURLToPath } from "node:url";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";
import { createServer } from "vite";

let server;
let api;
let session;
let Attendance;
let AttendanceReport;
let AttendanceReportResults;
let AttendanceRoster;
let formatWorkDuration;
let downloadAttendancePdf;

const member = {
    id: 3, restaurant_id: 7, name: "Sita", started_on: "2026-12-01", ended_on: null,
    normal_work_minutes: 600, schedule_change_from: "2026-12-24",
    work_schedules: [{ effective_from: "2026-12-01", normal_work_minutes: 600 }, { effective_from: "2026-12-24", normal_work_minutes: 660 }],
};
const report = {
    restaurant_id: 7, period: "week", day: "2026-12-23", date_from: "2026-12-21", date_to: "2026-12-27",
    today: "2026-12-23", time_zone: "Asia/Kolkata", members: [member],
    totals: { days_worked: 1, worked_seconds: 41400, overtime_seconds: 5400, incomplete_days: 1 },
    entries: [{
        member, days_worked: 1, worked_seconds: 41400, overtime_seconds: 5400, incomplete_days: 1,
        days: [
            { day: "2026-12-22", normal_work_minutes: 600, worked_seconds: 41400, overtime_seconds: 5400, incomplete: false, has_punches: true },
            { day: "2026-12-23", normal_work_minutes: 600, worked_seconds: 0, overtime_seconds: 0, incomplete: true, has_punches: true },
        ],
    }],
};
const restaurant = { id: 7, name: "Paneer House", location: "Central" };
const secondRestaurant = { id: 8, name: "Riverside", location: "North" };

before(async () => {
    server = await createServer({
        root: fileURLToPath(new URL("../", import.meta.url)),
        cacheDir: "node_modules/.vite-attendance-report-test",
        envDir: false,
        optimizeDeps: { noDiscovery: true },
        server: { middlewareMode: true, watch: null, hmr: false, ws: false },
        plugins: [{
            name: "attendance-report-fixtures",
            enforce: "pre",
            transform(_source, id) {
                if (id.endsWith("/src/providers/auth-provider.tsx")) return 'export const useAuth = () => ({ user: { role: "admin" } });';
                if (!id.endsWith("/src/lib/use-async.ts")) return;
                return `import { useLocation } from "react-router";
                    export const useAsync = (load) => {
                        const query = new URLSearchParams(useLocation().search);
                        const period = query.get("period") ?? "day";
                        const day = query.get("day") || undefined;
                        const member = query.get("member") || "";
                        const source = String(load);
                        const report = ${JSON.stringify(report)};
                        const all = query.get("restaurant") === "all";
                        const restaurants = all ? [${JSON.stringify(restaurant)}, ${JSON.stringify(secondRestaurant)}] : [${JSON.stringify(restaurant)}];
                        report.restaurants = restaurants;
                        if (all) {
                            report.restaurant_id = null;
                            const other = { ...report.members[0], id: 4, restaurant_id: 8 };
                            report.members.push(other);
                            report.entries.push({ ...report.entries[0], member: other });
                            for (const field of Object.keys(report.totals)) report.totals[field] *= 2;
                        }
                        if (member) report.entries = report.entries.filter(entry => entry.member.id === Number(member));
                        if (query.get("empty")) Object.assign(report, {
                            entries: [], members: [], totals: { days_worked: 0, worked_seconds: 0, overtime_seconds: 0, incomplete_days: 0 },
                        });
                        const data = source.includes("getAttendanceReport")
                            ? { selection: JSON.stringify([all ? undefined : 7, period, day, member]), report }
                            : source.includes("getAttendanceDay")
                                ? { restaurant_id: all ? null : 7, restaurants, day: day ?? report.today, today: report.today,
                                    time_zone: report.time_zone, can_record: true,
                                    entries: report.members.map(person => ({ member: person, punches: [], can_record: person.restaurant_id === 7 })) }
                            : source.includes("listAttendanceRoster")
                                ? { members: report.members, branches: [${JSON.stringify(restaurant)}] }
                            : source.includes("listRestaurants") ? restaurants
                            : undefined;
                        if (query.get("loading")) return { data: undefined, isLoading: true, reload: async () => {} };
                        if (query.get("failed")) return { data: undefined, isLoading: false, error: new Error("Report unavailable"), reload: async () => {} };
                        return { data, isLoading: false, reload: async () => {} };
                    };`;
            },
        }],
    });
    ({ api, session } = await server.ssrLoadModule("/src/lib/api.ts"));
    ({ Attendance } = await server.ssrLoadModule("/src/pages/attendance.tsx"));
    ({ AttendanceReport, AttendanceReportResults, formatWorkDuration } = await server.ssrLoadModule("/src/components/attendance/attendance-report.tsx"));
    ({ AttendanceRoster } = await server.ssrLoadModule("/src/components/users/attendance-roster.tsx"));
    ({ downloadAttendancePdf } = await server.ssrLoadModule("/src/lib/attendance-pdf.ts"));
});

after(() => server?.close());

const render = (component, props = {}, url = "/attendance") => renderToStaticMarkup(
    createElement(MemoryRouter, { initialEntries: [url] }, createElement(component, props)),
);

test("reports worked days and durations, daily assignments, OT, and missing checkouts", () => {
    const html = render(AttendanceReportResults, { report });
    assert.match(html, /Attendance report/);
    assert.match(html, /2026-12-21.*2026-12-27.*Asia\/Kolkata/);
    assert.match(html, /Sita/);
    assert.match(html, /Staff-days worked/);
    assert.match(html, /Hours worked/);
    assert.match(html, /11h 30m/);
    assert.match(html, /OT/);
    assert.match(html, /1h 30m/);
    assert.match(html, /Assigned: 10h 0m/);
    assert.match(html, /Checkout missing/);
    assert.match(html, /no time is estimated for open check-ins/);
    assert.match(html, /Daily breakdown/);
});

test("formats seconds without rounding OT boundaries or wrapping totals at 24 hours", () => {
    assert.equal(formatWorkDuration(0), "0h 0m");
    assert.equal(formatWorkDuration(3601), "1h 0m 1s");
    assert.equal(formatWorkDuration(5400), "1h 30m");
    assert.equal(formatWorkDuration(190800), "53h 0m");
});

test("report controls restore person, period and reference date from the URL", () => {
    for (const [period, label] of [["day", "Date"], ["week", "Week"], ["month", "Month"]]) {
        const html = render(AttendanceReport, { restaurantId: 7, restaurantPicker: createElement("span", {}, "Restaurant") },
            `/attendance?restaurant=7&view=report&period=${period}&day=2026-12-23&member=3`);
        assert.match(html, /All staff/);
        assert.match(html, /value="3" selected=""[^>]*>Sita/);
        assert.ok(html.includes(`value="${period}" selected="">${label}`));
        assert.match(html, /value="2026-12-23"/);
        assert.match(html, /Attendance report results/);
        assert.match(html, /Download PDF/);
    }
});

test("PDF export is disabled for loading or unavailable reports and enabled for a valid empty report", () => {
    for (const state of ["loading", "failed"]) {
        const html = render(AttendanceReport, { restaurantId: 7 }, `/attendance?view=report&${state}=1`);
        const button = html.match(/<button\b[^>]*>[\s\S]*?Download PDF[\s\S]*?<\/button>/)?.[0];
        assert.ok(button);
        assert.match(button, /\sdisabled(?:=|\s|>)/);
    }
    const empty = render(AttendanceReport, { restaurantId: 7 }, "/attendance?view=report&empty=1");
    const button = empty.match(/<button\b[^>]*>[\s\S]*?Download PDF[\s\S]*?<\/button>/)?.[0];
    assert.ok(button);
    assert.doesNotMatch(button, /\sdisabled(?:=|\s|>)/);
    assert.match(empty, /No staff were on this restaurant/);
});

test("PDF requests return binary content and send filters with bearer authentication", async (context) => {
    const bytes = "%PDF-1.4\nexample PDF";
    context.mock.method(session, "getToken", () => "captain-token");
    const requests = [];
    context.mock.method(globalThis, "fetch", async (url, init) => {
        requests.push({ url, authorization: init.headers.Authorization });
        return new Response(bytes, { headers: { "Content-Type": "application/pdf" } });
    });
    const blob = await api.getAttendanceReportPdf(7, { period: "month", day: "2026-12-23", memberId: 3 });
    assert.equal(await blob.text(), bytes);
    assert.equal(blob.type, "application/pdf");
    assert.deepEqual(requests, [{
        url: "/api/restaurants/7/attendance/report.pdf?period=month&day=2026-12-23&member_id=3",
        authorization: "Bearer captain-token",
    }]);
});

test("failed PDF requests keep normal API errors and expired-session handling", async (context) => {
    context.mock.method(session, "getToken", () => "expired-token");
    const clear = context.mock.method(session, "clear", () => {});
    const expired = context.mock.method(session, "onExpired", () => {});
    context.mock.method(globalThis, "fetch", async () => Response.json({ detail: "Sign in again" }, { status: 401 }));
    await assert.rejects(api.getAttendanceReportPdf(7), { status: 401, message: "Sign in again" });
    assert.equal(clear.mock.callCount(), 1);
    assert.equal(expired.mock.callCount(), 1);
});

test("PDF download uses the loaded report date and saves a scoped filename with cleaned-up resources", async (context) => {
    const blob = new Blob(["%PDF-1.4"], { type: "application/pdf" });
    const getPdf = context.mock.method(api, "getAttendanceReportPdf", async () => blob);
    const created = context.mock.method(URL, "createObjectURL", () => "blob:test-pdf");
    const revoked = context.mock.method(URL, "revokeObjectURL", () => {});
    const timers = [];
    context.mock.method(globalThis, "setTimeout", (callback, milliseconds) => { timers.push({ callback, milliseconds }); return 0; });
    const saved = [];
    const removed = [];
    const attached = [];
    const previousDocument = Object.getOwnPropertyDescriptor(globalThis, "document");
    Object.defineProperty(globalThis, "document", { configurable: true, value: {
        body: { appendChild: (link) => attached.push(link) },
        createElement: () => ({ href: "", download: "", click() { saved.push({ href: this.href, filename: this.download }); }, remove() { removed.push(this); } }),
    } });
    context.after(() => {
        if (previousDocument) Object.defineProperty(globalThis, "document", previousDocument);
        else delete globalThis.document;
    });

    await downloadAttendancePdf(report, 3);
    await downloadAttendancePdf(report);
    await downloadAttendancePdf({ ...report, restaurant_id: null }, 3);

    assert.deepEqual(getPdf.mock.calls.map(({ arguments: args }) => args), [
        [7, { period: "week", day: "2026-12-23", memberId: 3 }],
        [7, { period: "week", day: "2026-12-23" }],
        [null, { period: "week", day: "2026-12-23", memberId: 3 }],
    ]);
    assert.deepEqual(saved, [
        { href: "blob:test-pdf", filename: "attendance-7-week-2026-12-21-to-2026-12-27-member-3.pdf" },
        { href: "blob:test-pdf", filename: "attendance-7-week-2026-12-21-to-2026-12-27-all-staff.pdf" },
        { href: "blob:test-pdf", filename: "attendance-all-restaurants-week-2026-12-21-to-2026-12-27-member-3.pdf" },
    ]);
    assert.equal(attached.length, 3);
    assert.equal(removed.length, 3);
    assert.equal(created.mock.callCount(), 3);
    assert.equal(revoked.mock.callCount(), 0);
    for (const timer of timers) { assert.equal(timer.milliseconds, 1000); timer.callback(); }
    assert.equal(revoked.mock.callCount(), 3);
});

test("download failure does not save an error response as a PDF", async (context) => {
    context.mock.method(api, "getAttendanceReportPdf", async () => { throw new Error("PDF download unavailable"); });
    const created = context.mock.method(URL, "createObjectURL", () => "unused");
    await assert.rejects(downloadAttendancePdf(report), { message: "PDF download unavailable" });
    assert.equal(created.mock.callCount(), 0);
});

test("Attendance exposes Daily log and Report and opens a saved report link", () => {
    const html = render(Attendance, {}, "/attendance?restaurant=7&view=report&period=week&day=2026-12-23");
    assert.match(html, /Attendance view/);
    assert.match(html, />Daily log</);
    assert.match(html, />Report</);
    assert.match(html, /Attendance report results/);
});

test("the roster shows current hours and dated upcoming assignments", () => {
    const html = render(AttendanceRoster, { restaurants: [restaurant] });
    assert.match(html, /Normal: 10h 0m per day/);
    assert.match(html, /From 2026-12-24: 11h 0m per day/);
    assert.match(html, /value="all">All restaurants/);
});

test("All restaurants is retained in the daily log and shows staff branch labels", () => {
    const html = render(Attendance, {}, "/attendance?restaurant=all&view=log");
    assert.match(html, /value="all" selected="">All restaurants/);
    assert.match(html, /Paneer House · Central/);
    assert.match(html, /Riverside · North/);
    assert.equal([...html.matchAll(/>Sita<span/g)].length, 2);
    assert.doesNotMatch(html, /This restaurant is unavailable/);
    assert.match(html, /Search by name/);
});

test("combined reports and person choices distinguish staff with the same name", () => {
    const html = render(Attendance, {}, "/attendance?restaurant=all&view=report&period=month&day=2026-12-23");
    assert.match(html, /value="all" selected="">All restaurants/);
    assert.match(html, /Sita · Paneer House · Central/);
    assert.match(html, /Sita · Riverside · North/);
    assert.match(html, /value="month" selected="">Month/);
    assert.match(html, /value="2026-12-23"/);
    assert.match(html, /Download PDF/);
    assert.equal([...html.matchAll(/Daily breakdown/g)].length, 2);
});

test("a person-filtered all-restaurants report retains the combined scope and selected person", () => {
    const html = render(Attendance, {}, "/attendance?restaurant=all&view=report&period=week&day=2026-12-23&member=4");
    assert.match(html, /value="4" selected="">Sita · Riverside · North/);
    assert.equal([...html.matchAll(/Daily breakdown/g)].length, 1);
    assert.match(html, /Riverside · North/);
    assert.match(html, /value="all" selected="">All restaurants/);
});

test("combined attendance APIs use scoped endpoints and punches retain their actual branch", async (context) => {
    context.mock.method(session, "getToken", () => "captain-token");
    const requests = [];
    context.mock.method(globalThis, "fetch", async (url, init) => {
        requests.push({ url, method: init.method ?? "GET", body: init.body && JSON.parse(init.body), authorization: init.headers.Authorization });
        return url.includes(".pdf") ? new Response("%PDF-1.4", { headers: { "Content-Type": "application/pdf" } }) : Response.json(report);
    });
    await api.getAttendanceDay(undefined, "2026-12-23");
    await api.getAttendanceReport(undefined, { period: "month", day: "2026-12-23", memberId: 4 });
    await api.getAttendanceReportPdf(null, { period: "week", day: "2026-12-23" });
    await api.addAttendancePunch(8, 4, { day: "2026-12-23", kind: "check_in" });
    assert.deepEqual(requests.map(({ url }) => url), [
        "/api/attendance?day=2026-12-23",
        "/api/attendance/report?period=month&day=2026-12-23&member_id=4",
        "/api/attendance/report.pdf?period=week&day=2026-12-23",
        "/api/restaurants/8/attendance/4/punches",
    ]);
    assert.ok(requests.every(({ authorization }) => authorization === "Bearer captain-token"));
});

test("report API sends person and period filters without changing branch scope", async (context) => {
    context.mock.method(session, "getToken", () => "captain-token");
    const requests = [];
    context.mock.method(globalThis, "fetch", async (url, init) => {
        requests.push({ url, method: init.method ?? "GET", body: init.body && JSON.parse(init.body) });
        return Response.json(report);
    });
    await api.getAttendanceReport(7, { period: "month", day: "2026-12-23", memberId: 3 });
    await api.getAttendanceReport(7, { period: "day" });
    await api.addAttendanceMember({ name: "Sita", restaurant_id: 7, normal_work_minutes: 600 });
    await api.updateAttendanceMember(3, { normal_work_minutes: 660, effective_from: "2026-12-24" });
    assert.deepEqual(requests, [
        { url: "/api/restaurants/7/attendance/report?period=month&day=2026-12-23&member_id=3", method: "GET", body: undefined },
        { url: "/api/restaurants/7/attendance/report?period=day", method: "GET", body: undefined },
        { url: "/api/attendance/roster", method: "POST", body: { name: "Sita", restaurant_id: 7, normal_work_minutes: 600 } },
        { url: "/api/attendance/roster/3", method: "PATCH", body: { normal_work_minutes: 660, effective_from: "2026-12-24" } },
    ]);
});
