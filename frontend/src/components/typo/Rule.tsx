/** Editorial 分隔线: thin (单实线) / double (3px 双线) / dotted (点线). */
interface Props {
  variant?: "thin" | "double" | "dotted";
  className?: string;
}

export function Rule({ variant = "thin", className = "" }: Props) {
  const cls =
    variant === "double"
      ? "rule-double"
      : variant === "dotted"
        ? "rule-dotted"
        : "rule-h";
  return <hr className={`${cls} border-0 my-2 ${className}`} aria-hidden="true" />;
}
