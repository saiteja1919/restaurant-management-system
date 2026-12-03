import { useCallback, useEffect, useRef, useState } from "react";

export interface AsyncState<T> {
    data: T | undefined;
    error: Error | undefined;
    isLoading: boolean;
    reload: () => Promise<void>;
}

/** Runs `load` on mount (and when `deps` change) and exposes its result plus a `reload` function. */
export function useAsync<T>(load: () => Promise<T>, deps: unknown[] = []): AsyncState<T> {
    const [data, setData] = useState<T>();
    const [error, setError] = useState<Error>();
    const [isLoading, setIsLoading] = useState(true);
    const latest = useRef(0);

    const run = useCallback(load, deps);

    const reload = useCallback(async () => {
        const call = ++latest.current;
        setIsLoading(true);
        try {
            const result = await run();
            if (call === latest.current) {
                setData(result);
                setError(undefined);
            }
        } catch (err) {
            if (call === latest.current) setError(err as Error);
        } finally {
            if (call === latest.current) setIsLoading(false);
        }
    }, [run]);

    useEffect(() => {
        void reload();
    }, [reload]);

    return { data, error, isLoading, reload };
}
