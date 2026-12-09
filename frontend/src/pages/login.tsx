import { type FormEvent, useState } from "react";
import { Building02, CreditCard02, Lock01, Receipt, User01 } from "@untitledui/icons";
import { Button } from "@/components/base/buttons/button";
import { Form } from "@/components/base/form/form";
import { Input } from "@/components/base/input/input";
import { InlineError } from "@/components/feedback/error-banner";
import { BrandMark } from "@/components/layout/brand-mark";
import { useAuth } from "@/providers/auth-provider";

const HIGHLIGHTS = [
    { icon: Building02, text: "All your restaurants and menus in one place" },
    { icon: Receipt, text: "Pick a table and start the bill in seconds" },
    { icon: CreditCard02, text: "UPI and cash recorded against every bill" },
];

export const Login = () => {
    const { signIn, notice } = useAuth();
    const [username, setUsername] = useState("");
    const [password, setPassword] = useState("");
    const [isSubmitting, setIsSubmitting] = useState(false);
    const [error, setError] = useState<string>();

    const submit = async (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        setIsSubmitting(true);
        setError(undefined);
        try {
            await signIn(username, password);
        } catch (err) {
            setError((err as Error).message);
            setIsSubmitting(false);
        }
    };

    return (
        <div className="grid min-h-dvh bg-primary lg:grid-cols-2">
            <div className="flex flex-col px-5 py-8 sm:px-8">
                <BrandMark />
                <main className="mx-auto flex w-full max-w-sm flex-1 flex-col justify-center gap-8 py-12">
                    <div className="flex flex-col gap-2">
                        <h1 className="text-display-sm font-semibold text-primary">Welcome back</h1>
                        <p className="text-md text-tertiary">Sign in with the account your admin gave you.</p>
                    </div>
                    <Form onSubmit={submit} className="flex flex-col gap-5">
                        {notice && !error && <p className="rounded-lg bg-secondary px-3 py-2.5 text-sm text-secondary">{notice}</p>}
                        <InlineError message={error} />
                        <Input
                            autoFocus
                            isRequired
                            label="Username"
                            name="username"
                            autoComplete="username"
                            icon={User01}
                            value={username}
                            onChange={setUsername}
                        />
                        <Input
                            isRequired
                            label="Password"
                            type="password"
                            name="password"
                            autoComplete="current-password"
                            icon={Lock01}
                            value={password}
                            onChange={setPassword}
                        />
                        <Button type="submit" size="lg" isLoading={isSubmitting} showTextWhileLoading isDisabled={!username.trim() || !password}>
                            Sign in
                        </Button>
                    </Form>
                    <p className="text-sm text-tertiary">Forgot your password? Ask an admin to set a new one.</p>
                </main>
            </div>

            <aside className="hidden flex-col justify-center gap-10 bg-linear-to-br from-brand-700 via-brand-600 to-brand-500 p-16 text-white lg:flex">
                <p className="max-w-md text-display-md font-semibold">Every table, every bill, every rupee accounted for.</p>
                <ul className="flex flex-col gap-5">
                    {HIGHLIGHTS.map(({ icon: Icon, text }) => (
                        <li key={text} className="flex items-center gap-4 text-lg">
                            <span className="flex size-11 shrink-0 items-center justify-center rounded-xl bg-white/15">
                                <Icon className="size-5" aria-hidden="true" />
                            </span>
                            {text}
                        </li>
                    ))}
                </ul>
            </aside>
        </div>
    );
};
