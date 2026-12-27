import { useCallback, useEffect, useRef, useState } from "react";

export type LocationErrorCode = "unsupported" | "denied" | "unavailable" | "timeout";

export interface Position {
  latitude: number;
  longitude: number;
  /** Radius in metres: the browser is 95 % sure to be inside. */
  accuracy: number;
  at: number;
}

export type LocationState =
  | { status: "searching" }
  | { status: "found"; position: Position }
  | { status: "error"; code: LocationErrorCode };

// Above this radius, the position names a district rather than a place.
export const IMPRECISE_METRES = 200;

/**
 * Asks the browser for the position, once, then again with refresh(). It is a single reading, not
 * a tracking: the numbers must not change while the user is reading them out on the phone.
 * Kept in memory only, never sent to the API nor to the LLM.
 */
export function useLocation(): [LocationState, () => void] {
  const [state, setState] = useState<LocationState>({ status: "searching" });
  // Number of the last request: the answers of the previous ones are ignored.
  const request = useRef(0);

  const refresh = useCallback(() => {
    const current = ++request.current;
    const show = (next: LocationState) => {
      if (current === request.current) setState(next);
    };
    // Also refused by the browsers on plain http, except on localhost.
    if (!navigator.geolocation || !window.isSecureContext) return show({ status: "error", code: "unsupported" });
    show({ status: "searching" });
    navigator.geolocation.getCurrentPosition(
      ({ coords, timestamp }) =>
        show({
          status: "found",
          position: {
            latitude: coords.latitude,
            longitude: coords.longitude,
            accuracy: Math.max(1, Math.round(coords.accuracy)),
            at: timestamp,
          },
        }),
      ({ code }) =>
        show({ status: "error", code: code === 1 ? "denied" : code === 3 ? "timeout" : "unavailable" }),
      { enableHighAccuracy: true, timeout: 20_000, maximumAge: 0 },
    );
  }, []);

  useEffect(() => {
    refresh();
    return () => {
      request.current++;
    };
  }, [refresh]);

  return [state, refresh];
}

/** Five decimals: about one metre. */
export function coordinates({ latitude, longitude }: Position): string {
  return `${latitude.toFixed(5)}, ${longitude.toFixed(5)}`;
}

/** Opening this link gives the position to OpenStreetMap. */
export function mapLink({ latitude, longitude }: Position): string {
  const [lat, lon] = [latitude.toFixed(5), longitude.toFixed(5)];
  return `https://www.openstreetmap.org/?mlat=${lat}&mlon=${lon}#map=17/${lat}/${lon}`;
}
