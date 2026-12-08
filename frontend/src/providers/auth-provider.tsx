import { type PropsWithChildren, createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ApiError, type User, api, session } from "@/lib/api";

interface AuthState {
    user: User | undefined;
    /** True while a saved token is being checked. */
    isChecking: boolean;
    /** Why the saved sign-in couldn't be checked (e.g. the API is down). */
    error: Error | undefined;
    /** Shown on the sign-in page after an automatic sign-out. */
    notice: string | undefined;
    signIn: (username: string, password: string) => Promise<void>;
    signOut: () => void;
    retry: () => void;
}

const AuthContext = createContext<AuthState | undefined>(undefined);

export const AuthProvider = ({ children }: PropsWithChildren) => {
    const [user, setUser] = useState<User>();
    const [isChecking, setIsChecking] = useState(() => !!session.getToken());
    const [error, setError] = useState<Error>();
    const [notice, setNotice] = useState<string>();

    const check = useCallback(async () => {
        if (!session.getToken()) return;
        setIsChecking(true);
        setError(undefined);
        try {
            setUser(await api.getMe());
        } catch (err) {
            // A 401 already cleared the token and shows the sign-in page.
            if ((err as ApiError).status !== 401) setError(err as Error);
        } finally {
            setIsChecking(false);
        }
    }, []);

    useEffect(() => {
        session.onExpired = () => {
            setUser(undefined);
            setNotice("Your session has ended. Please sign in again.");
        };
        void check();
        return () => {
            session.onExpired = () => {};
        };
    }, [check]);

    const signIn = useCallback(async (username: string, password: string) => {
        session.clear();
        const result = await api.login(username, password);
        session.setToken(result.access_token);
        setNotice(undefined);
        setError(undefined);
        setUser(result.user);
    }, []);

    const signOut = useCallback(() => {
        session.clear();
        setNotice(undefined);
        setError(undefined);
        setUser(undefined);
    }, []);

    const value = useMemo(
        () => ({ user, isChecking, error, notice, signIn, signOut, retry: () => void check() }),
        [user, isChecking, error, notice, signIn, signOut, check],
    );
    return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
};

export const useAuth = () => {
    const value = useContext(AuthContext);
    if (!value) throw new Error("useAuth must be used inside AuthProvider");
    return value;
};
