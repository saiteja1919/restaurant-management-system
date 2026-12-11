import { Checkbox } from "@/components/base/checkbox/checkbox";
import { RadioButton, RadioGroup } from "@/components/base/radio-buttons/radio-buttons";

export interface Scope {
    /** True for every restaurant on the menu (the default menu), false for the restaurants in `ids`. */
    all: boolean;
    ids: number[];
    /** With chosen restaurants: also change the default menu (the template). Restaurants not chosen keep what they sell. */
    includeDefault?: boolean;
}

/** Start with the restaurant being viewed, or every restaurant when the default menu is shown. */
export const initialScope = (restaurantId?: number): Scope => (restaurantId === undefined ? { all: true, ids: [] } : { all: false, ids: [restaurantId] });

interface RestaurantScopeProps {
    label: string;
    allLabel: string;
    restaurants: { id: number; name: string }[];
    value: Scope;
    onChange: (scope: Scope) => void;
    isDisabled?: boolean;
    /** Offer the default menu (template only) next to the restaurants. */
    withDefault?: boolean;
    /** Text under the default menu option, for what choosing it does here. */
    defaultHint?: string;
    /** Show the default menu option ticked and fixed, for changes that always reach it. */
    isDefaultLocked?: boolean;
}

/** "All restaurants" or a ticked list of the restaurants that serve the menu, optionally with the default menu. */
export const RestaurantScope = ({
    label,
    allLabel,
    restaurants,
    value,
    onChange,
    isDisabled,
    withDefault,
    defaultHint,
    isDefaultLocked,
}: RestaurantScopeProps) => (
    <div className="flex flex-col gap-2">
        <RadioGroup
            aria-label={label}
            value={value.all ? "all" : "some"}
            isDisabled={isDisabled}
            onChange={(choice) => onChange({ ...value, all: choice === "all" })}
            className="gap-2"
        >
            <RadioButton value="all" label={allLabel} />
            <RadioButton value="some" label="Only the restaurants I choose" />
        </RadioGroup>
        {!value.all && (
            <div className="ml-6 flex flex-col gap-2 rounded-lg bg-secondary p-3">
                {withDefault && (
                    <Checkbox
                        label="Default menu (template only)"
                        hint={defaultHint ?? "Changes the menu itself. Restaurants you don't choose keep selling items as they do now."}
                        isDisabled={isDisabled || isDefaultLocked}
                        isSelected={isDefaultLocked || !!value.includeDefault}
                        onChange={(includeDefault) => onChange({ ...value, includeDefault })}
                    />
                )}
                {restaurants.map((r) => (
                    <Checkbox
                        key={r.id}
                        label={r.name}
                        isDisabled={isDisabled}
                        isSelected={value.ids.includes(r.id)}
                        onChange={(isSelected) => onChange({ ...value, ids: isSelected ? [...value.ids, r.id] : value.ids.filter((id) => id !== r.id) })}
                    />
                ))}
                {value.ids.length === 0 && !value.includeDefault && !isDefaultLocked && (
                    <p className="text-xs text-error-primary">
                        {withDefault ? "Choose the default menu or at least one restaurant." : "Choose at least one restaurant."}
                    </p>
                )}
            </div>
        )}
    </div>
);

/** Whether a choice of chosen restaurants names somewhere to apply the change. */
export const isScopeEmpty = (scope: Scope) => !scope.all && scope.ids.length === 0 && !scope.includeDefault;
