import { type Menu, type Restaurant, api } from "./api";

export interface MenuWithRestaurants extends Menu {
    restaurants: Restaurant[];
}

export interface MenuWithItemCount extends MenuWithRestaurants {
    itemCount: number;
}

export interface Catalog<M extends MenuWithRestaurants = MenuWithRestaurants> {
    restaurants: Restaurant[];
    menus: M[];
    menusByRestaurant: Map<number, Menu[]>;
}

/** Every restaurant and menu, and which menus are served where. Admins only. */
export async function loadCatalog(): Promise<Catalog> {
    const [restaurants, menus] = await Promise.all([api.listRestaurants(), api.listMenus()]);
    return buildCatalog(restaurants, menus);
}

/** The catalog plus each menu's item count. Fetches every menu's items, so use it only where counts are shown. */
export async function loadCatalogWithItemCounts(): Promise<Catalog<MenuWithItemCount>> {
    const [restaurants, menus] = await Promise.all([api.listRestaurants(), api.listMenus()]);
    const [catalog, details] = await Promise.all([buildCatalog(restaurants, menus), Promise.all(menus.map((m) => api.getMenu(m.id)))]);
    return { ...catalog, menus: catalog.menus.map((menu, i) => ({ ...menu, itemCount: details[i].items.length })) };
}

async function buildCatalog(restaurants: Restaurant[], allMenus: Menu[]): Promise<Catalog> {
    const assigned = await Promise.all(restaurants.map((r) => api.listRestaurantMenus(r.id)));
    const menusByRestaurant = new Map(restaurants.map((r, i) => [r.id, assigned[i]]));
    const menus = allMenus.map((menu) => ({
        ...menu,
        restaurants: restaurants.filter((_, r) => assigned[r].some((m) => m.id === menu.id)),
    }));
    return { restaurants, menus, menusByRestaurant };
}
