import { type Menu, type Restaurant, api } from "./api";

export interface MenuWithRestaurants extends Menu {
    restaurants: Restaurant[];
    itemCount: number;
}

export interface Catalog {
    restaurants: Restaurant[];
    menus: MenuWithRestaurants[];
    menusByRestaurant: Map<number, Menu[]>;
}

/** Every restaurant and menu, and which menus are served where. Admins only. */
export async function loadCatalog(): Promise<Catalog> {
    const [restaurants, allMenus] = await Promise.all([api.listRestaurants(), api.listMenus()]);
    const [assigned, details] = await Promise.all([
        Promise.all(restaurants.map((r) => api.listRestaurantMenus(r.id))),
        Promise.all(allMenus.map((m) => api.getMenu(m.id))),
    ]);

    const menusByRestaurant = new Map(restaurants.map((r, i) => [r.id, assigned[i]]));
    const menus = allMenus.map((menu, i) => ({
        ...menu,
        restaurants: restaurants.filter((_, r) => assigned[r].some((m) => m.id === menu.id)),
        itemCount: details[i].items.length,
    }));
    return { restaurants, menus, menusByRestaurant };
}
