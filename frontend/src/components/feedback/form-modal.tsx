import type { FC, FormEvent, ReactNode } from "react";
import { Heading as AriaHeading } from "react-aria-components";
import { Dialog, Modal, ModalOverlay } from "@/components/application/modals/modal";
import { Button } from "@/components/base/buttons/button";
import { CloseButton } from "@/components/base/buttons/close-button";
import { Form } from "@/components/base/form/form";
import { FeaturedIcon } from "@/components/foundations/featured-icon/featured-icon";
import { InlineError } from "./error-banner";

interface FormModalProps {
    isOpen: boolean;
    onOpenChange: (isOpen: boolean) => void;
    icon: FC<{ className?: string }>;
    title: string;
    description?: string;
    submitLabel: string;
    dismissLabel?: string;
    isDestructive?: boolean;
    isSubmitting?: boolean;
    isSubmitDisabled?: boolean;
    error?: string;
    onSubmit: () => void;
    children?: ReactNode;
    /** Modal width. */
    width?: "md" | "lg";
}

export const FormModal = ({
    isOpen,
    onOpenChange,
    icon,
    title,
    description,
    submitLabel,
    dismissLabel = "Cancel",
    isDestructive,
    isSubmitting,
    isSubmitDisabled,
    error,
    onSubmit,
    children,
    width = "md",
}: FormModalProps) => {
    const handleSubmit = (event: FormEvent<HTMLFormElement>) => {
        event.preventDefault();
        onSubmit();
    };

    return (
        <ModalOverlay isOpen={isOpen} onOpenChange={onOpenChange} isDismissable={!isSubmitting}>
            <Modal className={width === "lg" ? "sm:max-w-xl" : "sm:max-w-md"}>
                <Dialog>
                    <Form validationBehavior="aria" onSubmit={handleSubmit} className="flex w-full flex-col">
                        <div className="relative flex flex-col gap-4 px-4 pt-5 sm:px-6 sm:pt-6">
                            <FeaturedIcon icon={icon} color="brand" theme="light" size="lg" />
                            <div className="flex flex-col gap-0.5">
                                <AriaHeading slot="title" className="text-md font-semibold text-primary">
                                    {title}
                                </AriaHeading>
                                {description && <p className="break-words text-sm text-tertiary">{description}</p>}
                            </div>
                            <CloseButton onPress={() => onOpenChange(false)} className="absolute top-3 right-3" />
                        </div>

                        <div className="flex flex-col gap-4 px-4 pt-5 sm:px-6">
                            {children}
                            <InlineError message={error} />
                        </div>

                        <div className="flex flex-col-reverse gap-3 p-4 pt-6 sm:grid sm:grid-cols-2 sm:px-6 sm:pt-8 sm:pb-6">
                            <Button type="button" color="secondary" size="lg" className="min-w-0 whitespace-normal text-center" onClick={() => onOpenChange(false)} isDisabled={isSubmitting}>
                                {dismissLabel}
                            </Button>
                            <Button
                                type="submit"
                                size="lg"
                                className="min-w-0 whitespace-normal text-center"
                                color={isDestructive ? "primary-destructive" : "primary"}
                                isLoading={isSubmitting}
                                showTextWhileLoading
                                isDisabled={isSubmitDisabled}
                            >
                                {submitLabel}
                            </Button>
                        </div>
                    </Form>
                </Dialog>
            </Modal>
        </ModalOverlay>
    );
};
