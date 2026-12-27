import type { ReactNode } from "react";

function icon(paths: ReactNode) {
  return function Icon({ size = 20 }: { size?: number }) {
    return (
      <svg
        width={size}
        height={size}
        viewBox="0 0 24 24"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.7"
        strokeLinecap="round"
        strokeLinejoin="round"
        aria-hidden="true"
      >
        {paths}
      </svg>
    );
  };
}

export const SparkleIcon = icon(
  <>
    <path d="M10 6.500c.7 4.2 1.8 5.3 6 6-4.2.7-5.3 1.8-6 6-.7-4.2-1.8-5.3-6-6 4.2-.7 5.3-1.8 6-6Z" />
    <path d="M18 3c.3 1.9.8 2.4 2.7 2.7-1.9.3-2.4.8-2.7 2.7-.3-1.9-.8-2.4-2.7-2.700C17.2 5.4 17.7 4.9 18 3Z" />
  </>,
);
export const HistoryIcon = icon(
  <>
    <path d="M3.5 12a8.5 8.5 0 1 0 2.7-6.200L3.5 8.3" />
    <path d="M3.5 3.800v4.500H8M12 7.500V12l3 2" />
  </>,
);
export const SettingsIcon = icon(
  <>
    <path d="M4 7.500h9M18.5 7.500H20M4 16.500h1.500M11 16.500h9" />
    <circle cx="15.7" cy="7.5" r="2.7" />
    <circle cx="8.3" cy="16.5" r="2.7" />
  </>,
);
export const MoonIcon = icon(<path d="M20 14.200A8.3 8.3 0 0 1 9.8 4a8.3 8.3 0 1 0 10.2 10.200Z" />);
export const SunIcon = icon(
  <>
    <circle cx="12" cy="12" r="3.8" />
    <path d="M12 3v1.800M12 19.200V21M3 12h1.800M19.2 12H21M5.6 5.600l1.3 1.300M17.1 17.100l1.3 1.300M5.6 18.400l1.3-1.300M17.1 6.900l1.3-1.3" />
  </>,
);
export const PlusIcon = icon(<path d="M12 5.500v13M5.5 12h13" />);
export const PhoneIcon = icon(
  <path d="M8.6 4H6a2 2 0 0 0-2 2.200A15.5 15.5 0 0 0 17.8 20a2 2 0 0 0 2.2-2v-2.600l-4.3-1.7-1.8 1.900a12 12 0 0 1-5.5-5.500l1.9-1.800L8.6 4Z" />,
);
export const SendIcon = icon(<path className="flip-rtl" d="M20 4 3.8 9.800l6.7 3.700L20 4Zm0 0-5.8 16.2-3.7-6.7" />);
export const MicIcon = icon(
  <>
    <rect x="9" y="3.5" width="6" height="11" rx="3" />
    <path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3" />
  </>,
);
export const StopIcon = icon(<rect x="7" y="7" width="10" height="10" rx="2.5" fill="currentColor" />);
export const SpeakerIcon = icon(
  <path d="M4 9.5v5h3.5l4.5 4v-13l-4.5 4H4ZM15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a7.8 7.8 0 0 1 0 11" />,
);
export const PinIcon = icon(
  <>
    <path d="M12 21c-4.3-4.4-6.5-7.8-6.5-10.7a6.5 6.5 0 0 1 13 0c0 2.9-2.2 6.3-6.5 10.7Z" />
    <circle cx="12" cy="10.3" r="2.3" />
  </>,
);
export const MapIcon = icon(<path d="m9 5-5 2v12l5-2 6 2 5-2V5l-5 2-6-2ZM9 5v12M15 7v12" />);
export const ReportIcon = icon(
  <path d="M9 5H7.500A2 2 0 0 0 5.500 7v11.500a2 2 0 0 0 2 2h9a2 2 0 0 0 2-2V7a2 2 0 0 0-2-2H15M9 3.500h6v3H9ZM12 10.500v5.500M9.250 13.250h5.500" />,
);
export const PrintIcon = icon(
  <path d="M7.500 9V4h9v5M7.500 17H6a2 2 0 0 1-2-2v-4a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v4a2 2 0 0 1-2 2h-1.500M7.500 14h9v6h-9Z" />,
);
export const CloseIcon = icon(<path d="m6.5 6.5 11 11M17.5 6.5l-11 11" />);
export const GlobeIcon = icon(
  <>
    <circle cx="12" cy="12" r="8.5" />
    <path d="M3.5 12h17M12 3.500c2.4 2.3 3.6 5.1 3.6 8.500s-1.2 6.2-3.6 8.500c-2.4-2.3-3.6-5.1-3.6-8.500s1.2-6.2 3.6-8.500Z" />
  </>,
);
export const CopyIcon = icon(
  <>
    <rect x="8.5" y="8.5" width="11.5" height="11.5" rx="3" />
    <path d="M15.5 8.500V7a3 3 0 0 0-3-3H7a3 3 0 0 0-3 3v5.500a3 3 0 0 0 3 3h1.5" />
  </>,
);
export const ChevronIcon = icon(<path d="m6 9.5 6 6 6-6" />);
export const TranslateIcon = icon(
  <path d="M3.5 6.5h10M8.5 4v2.500M11.5 6.500c-.8 3.7-3.5 6.6-7 8M5.8 9.500c1.2 2.3 3 4 5.2 5M12.5 20l4-9.5 4 9.500M13.8 17h5.4" />,
);
export const CheckIcon = icon(<path d="m5 12.5 4.5 4.500L19 7.5" />);
export const TrashIcon = icon(
  <path d="M4.5 6.500h15M9.5 6.500v-2h5v2M6.5 6.500l.8 13h9.400l.8-13M10.3 10.500v5M13.7 10.500v5" />,
);
export const RetryIcon = icon(<path d="M20 12a8 8 0 1 1-2.5-5.800L20 8.500M20 4v4.500h-4.5" />);

/** Rounded first-aid cross, filled with the brushed gradient defined in styles.css. */
export function Logo() {
  return <span className="logo" aria-hidden="true" />;
}
