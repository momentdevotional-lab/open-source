import { cx } from "../util";

/**
 * DON'T CARE anime dragon mascot icon mark (`public/icon-192.png`).
 * Preserves the animated dragon avatar (`Avatar.tsx`) separately inside chat.
 */
export function BrandMark({ size = 72, className }: { size?: number; className?: string }) {
  return (
    <img
      src="/icon-192.png"
      alt="DON'T CARE"
      width={size}
      height={size}
      draggable={false}
      className={cx("block shrink-0 select-none rounded-2xl shadow-sm ring-1 ring-slate-200/80", className)}
      style={{ width: size, height: size }}
    />
  );
}
