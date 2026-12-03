import { type Menu, type Restaurant, api } from "./api";

/**
 * The backend has no `GET /menus` endpoint yet, so the menu catalog is built from
 * the menus assigned to each restaurant, plus menus created from this browser
 * that are not assigned anywhere yet (remembered in localStorage).
 */

const STORAGE_KEY = "rms.created-menus";

export function rememberMenu(menu: Menu) {
    const menus = readRemembered().filter((m) => m.id !== menu.id);
    localStorage.setItem(STORAGE_KEY, JSON.stringify([...menus, menu]));
}

function readRemembered(): Menu[] {
    try {
        return JSON.parse(localStorage.getItem(STORAGE_KEY) ?? "[]");
    } catch {
        return [];
    }
}

export interface MenuWithRestaurants extends Menu {
    restaurants: Restaurant[];
    itemCount: number;
}

export interface Catalog {
    restaurants: Restaurant[];
    menus: MenuWithRestaurants[];
    menusByRestaurant: Map<number, Menu[]>;
}

export async function loadCatalog(): Promise<Catalog> {
    const restaurants = await api.listRestaurants();
    const assigned = await Promise.all(restaurants.map((r) => api.listRestaurantMenus(r.id)));

    const menusByRestaurant = new Map<number, Menu[]>();
    const byId = new Map<number, MenuWithRestaurants>();

    restaurants.forEach((restaurant, index) => {
        menusByRestaurant.set(restaurant.id, assigned[index]);
        for (const menu of assigned[index]) {
            const entry = byId.get(menu.id) ?? { ...menu, restaurants: [], itemCount: 0 };
            entry.restaurants.push(restaurant);
            byId.set(menu.id, entry);
        }
    });

    for (const menu of readRemembered()) {
        if (!byId.has(menu.id)) byId.set(menu.id, { ...menu, restaurants: [], itemCount: 0 });
    }

    const menus = [...byId.values()].sort((a, b) => a.id - b.id);
    const details = await Promise.allSettled(menus.map((m) => api.getMenu(m.id)));
    details.forEach((result, i) => {
        if (result.status === "fulfilled") menus[i].itemCount = result.value.items.length;
    });
    return { restaurants, menus, menusByRestaurant };
}
