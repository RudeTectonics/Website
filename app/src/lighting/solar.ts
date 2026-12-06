import { Vector3 } from 'three';
import { DEG } from '../core/math';

import { SITE } from '../config/experience';

/**
 * Astronomy for the Meridian. World frame: +X east, −Z north, +Y up.
 * Solar time is used throughout (no equation of time): 12:00 = the sun on the meridian.
 */

export function dayOfYear(date = new Date()): number {
  const start = new Date(date.getFullYear(), 0, 0);
  return Math.floor((date.getTime() - start.getTime()) / 86400000);
}

export function declination(doy: number): number {
  return -23.44 * DEG * Math.cos(((2 * Math.PI) / 365) * (doy + 10));
}

export interface SunState {
  hour: number;
  altitude: number; // radians
  azimuth: number; // radians, from north toward east
  direction: Vector3; // unit vector toward the sun, world frame
}

export class SolarModel {
  readonly lat = SITE.latitudeDeg * DEG;
  readonly decl: number;
  readonly sunrise: number;
  readonly sunset: number;

  constructor(doy = SITE.dayOfYear ?? dayOfYear()) {
    this.decl = declination(doy);
    const cosH0 = -Math.tan(this.lat) * Math.tan(this.decl);
    const H0 = Math.acos(Math.max(-1, Math.min(1, cosH0))) / DEG / 15; // hours
    this.sunrise = 12 - H0;
    this.sunset = 12 + H0;
  }

  /** solar phase (0 = sunrise, 1 = sunset) → solar hour */
  hourForPhase(phase: number): number {
    return this.sunrise + phase * (this.sunset - this.sunrise);
  }

  /** the afternoon hour at which the sun stands at this elevation (degrees); below the horizon it continues past sunset */
  hourForElevation(deg: number): number {
    let lo = 12;
    let hi = this.sunset + 3;
    const v = new Vector3();
    for (let i = 0; i < 40; i++) {
      const mid = (lo + hi) / 2;
      if (this.sunAt(mid, v).altitude / DEG > deg) lo = mid;
      else hi = mid;
    }
    return (lo + hi) / 2;
  }

  sunAt(hour: number, out = new Vector3()): SunState {
    const H = (hour - 12) * 15 * DEG;
    const { lat, decl } = this;
    const sinAlt = Math.sin(lat) * Math.sin(decl) + Math.cos(lat) * Math.cos(decl) * Math.cos(H);
    const altitude = Math.asin(sinAlt);
    const azimuth = Math.atan2(-Math.cos(decl) * Math.sin(H), Math.sin(decl) * Math.cos(lat) - Math.cos(decl) * Math.cos(H) * Math.sin(lat));
    const c = Math.cos(altitude);
    out.set(Math.sin(azimuth) * c, sinAlt, -Math.cos(azimuth) * c).normalize();
    return { hour, altitude, azimuth, direction: out };
  }
}

/**
 * Horizontal sundial: angle of the hour line from the noon (north) line.
 * tan θ = sin φ · tan h. Negative = west of north (morning shadows fall west).
 */
export function hourLineAngle(hour: number, latRad = SITE.latitudeDeg * DEG): number {
  const h = (hour - 12) * 15 * DEG;
  if (Math.abs(hour - 12) >= 6) return Math.sign(hour - 12) * (Math.PI / 2);
  return Math.atan(Math.sin(latRad) * Math.tan(h));
}

export function formatSolarTime(hour: number): string {
  const h = ((hour % 24) + 24) % 24;
  const hh = Math.floor(h);
  const mm = Math.floor((h - hh) * 60);
  return `${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`;
}
