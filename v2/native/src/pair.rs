//! Stage 1 pair assessment (`Preprocess/association_model.py::assess_pair`) in Rust (2.69.1).
//!
//! The function must return the very same floats as the Python code on the same interpreter, because Stage 1 decides
//! associations by comparing them (`normalized_separation > max_nsep`, `score >= 1e-5`, the ranking of candidates).
//! So every operation is the one CPython performs, in the same order, and nothing is left to the compiler:
//!   * `math.sin / cos / asin / exp / atan2 / sqrt` call the platform C library, as CPython does (`math.atan2` first
//!     applies CPython's own special cases, `m_atan2`, copied below);
//!   * `x ** 2` is CPython's `float_pow`, which ends in the C library's `pow(|x|, 2.0)` (not `x * x`): `pow` is called
//!     through an opaque exponent so that the compiler cannot turn it into a multiplication;
//!   * `math.hypot` is CPython's own algorithm (`vector_norm`, not the C library's `hypot`), which differs between 3.11
//!     (Dekker splitting, three accumulators) and 3.12+ (fma); the caller passes which one to use and the Python side
//!     uses the kernel only on interpreters whose algorithm is copied here;
//!   * `math.radians / degrees` multiply by `pi / 180` and `180 / pi` computed in double precision;
//!   * `%` is Python's floor modulo; `max(a, b)` / `min(a, b)` are Python's (the first argument wins unless the second
//!     is strictly greater / smaller, which matters for NaN);
//!   * Rust never contracts `a * b + c` into a fused multiply-add on its own, so the arithmetic rounds as in C.
//! The equivalence tests (`Preprocess/tests/test_native_pair.py`) compare this function with `assess_pair` on random
//! and on real Stage 1 inputs; the Unit tests and the app build run them.

use std::hint::black_box;

extern "C" {
    fn pow(x: f64, y: f64) -> f64;
}

const PI: f64 = std::f64::consts::PI;
const DEG_TO_RAD: f64 = PI / 180.0; // CPython: degToRad = Py_MATH_PI / 180.0
const RAD_TO_DEG: f64 = 180.0 / PI; // CPython: radToDeg = 180.0 / Py_MATH_PI

#[inline]
fn radians(x: f64) -> f64 {
    x * DEG_TO_RAD
}

#[inline]
fn degrees(x: f64) -> f64 {
    x * RAD_TO_DEG
}

/// Python `max(a, b)` for floats.
#[inline]
fn py_max(a: f64, b: f64) -> f64 {
    if b > a {
        b
    } else {
        a
    }
}

/// Python `min(a, b)` for floats.
#[inline]
fn py_min(a: f64, b: f64) -> f64 {
    if b < a {
        b
    } else {
        a
    }
}

/// Python `x % y` for floats (floatobject.c `float_rem`).
#[inline]
fn py_mod(x: f64, y: f64) -> f64 {
    let m = x % y; // C fmod
    if m != 0.0 {
        if (y < 0.0) != (m < 0.0) {
            m + y
        } else {
            m
        }
    } else {
        0.0f64.copysign(y)
    }
}

/// Python `x ** 2.0` for a float x (floatobject.c `float_pow` with a finite, even, integral exponent).
#[inline]
fn py_square(x: f64) -> f64 {
    if x.is_nan() {
        return x;
    }
    let a = x.abs(); // negative base, even exponent: pow(-x, 2) without negation
    if a == 0.0 {
        return 0.0;
    }
    if a == 1.0 {
        return 1.0;
    }
    if a.is_infinite() {
        return f64::INFINITY;
    }
    unsafe { pow(a, black_box(2.0)) }
}

/// CPython `m_atan2` (mathmodule.c), the same in 3.11-3.13.
fn py_atan2(y: f64, x: f64) -> f64 {
    if x.is_nan() || y.is_nan() {
        return f64::NAN;
    }
    if y.is_infinite() {
        if x.is_infinite() {
            return if 1.0f64.copysign(x) == 1.0 { (0.25 * PI).copysign(y) } else { (0.75 * PI).copysign(y) };
        }
        return (0.5 * PI).copysign(y);
    }
    if x.is_infinite() || y == 0.0 {
        return if 1.0f64.copysign(x) == 1.0 { 0.0f64.copysign(y) } else { PI.copysign(y) };
    }
    y.atan2(x)
}

#[inline]
fn frexp_exp(x: f64) -> i32 {
    // exponent e of x = m * 2**e with 0.5 <= |m| < 1 (x finite, non-zero, normal or subnormal)
    let bits = x.to_bits();
    let e = ((bits >> 52) & 0x7ff) as i32;
    if e == 0 {
        // subnormal: normalise
        let m = x * f64::from_bits(0x4350000000000000); // 2**54
        return frexp_exp(m) - 54;
    }
    e - 1022
}

#[inline]
fn ldexp1(e: i32) -> f64 {
    // 2**e exactly (C ldexp(1.0, e)) for -1074 <= e <= 1023, the range vector_norm uses it in
    if e >= -1022 {
        f64::from_bits(((e + 1023) as u64) << 52)
    } else {
        f64::from_bits(1u64 << (e + 1074)) // subnormal
    }
}

/// CPython 3.12+ `vector_norm` for two coordinates (`math.hypot(x, y)`).
fn hypot_312(x: f64, y: f64) -> f64 {
    let v = [x.abs(), y.abs()];
    let found_nan = v[0].is_nan() || v[1].is_nan();
    let mut max = 0.0f64;
    for &c in &v {
        if c > max {
            max = c;
        }
    }
    vector_norm_312(v, max, found_nan)
}

fn vector_norm_312(mut vec: [f64; 2], max: f64, found_nan: bool) -> f64 {
    if max.is_infinite() {
        return max;
    }
    if found_nan {
        return f64::NAN;
    }
    if max == 0.0 {
        return max;
    }
    let max_e = frexp_exp(max);
    if max_e < -1023 {
        for c in vec.iter_mut() {
            *c /= f64::MIN_POSITIVE;
        }
        return f64::MIN_POSITIVE * vector_norm_312(vec, max / f64::MIN_POSITIVE, found_nan);
    }
    let scale = ldexp1(-max_e);
    let (mut csum, mut frac1, mut frac2) = (1.0f64, 0.0f64, 0.0f64);
    for &c in &vec {
        let x = c * scale;
        let (pr_hi, pr_lo) = dl_mul(x, x);
        let (sm_hi, sm_lo) = dl_fast_sum(csum, pr_hi);
        csum = sm_hi;
        frac1 += pr_lo;
        frac2 += sm_lo;
    }
    let mut h = (csum - 1.0 + (frac1 + frac2)).sqrt();
    let (pr_hi, pr_lo) = dl_mul(-h, h);
    let (sm_hi, sm_lo) = dl_fast_sum(csum, pr_hi);
    csum = sm_hi;
    frac1 += pr_lo;
    frac2 += sm_lo;
    let x = csum - 1.0 + (frac1 + frac2);
    h += x / (2.0 * h);
    h / scale
}

#[inline]
fn dl_fast_sum(a: f64, b: f64) -> (f64, f64) {
    let x = a + b;
    let y = (a - x) + b;
    (x, y)
}

#[inline]
fn dl_mul(x: f64, y: f64) -> (f64, f64) {
    let z = x * y;
    let zz = x.mul_add(y, -z); // fma: the exact error of the product
    (z, zz)
}

/// CPython 3.11 `vector_norm` for two coordinates.
fn hypot_311(x: f64, y: f64) -> f64 {
    let v = [x.abs(), y.abs()];
    let found_nan = v[0].is_nan() || v[1].is_nan();
    let mut max = 0.0f64;
    for &c in &v {
        if c > max {
            max = c;
        }
    }
    if max.is_infinite() {
        return max;
    }
    if found_nan {
        return f64::NAN;
    }
    if max == 0.0 {
        return max;
    }
    const T27: f64 = 134217729.0;
    let max_e = frexp_exp(max);
    if max_e >= -1023 {
        let scale = ldexp1(-max_e);
        let (mut csum, mut frac1, mut frac2, mut frac3) = (1.0f64, 0.0f64, 0.0f64, 0.0f64);
        for &c in &v {
            let x = c * scale;
            let t = x * T27;
            let hi = t - (t - x);
            let lo = x - hi;
            let x = hi * hi;
            let old = csum;
            csum += x;
            frac1 += (old - csum) + x;
            let x = 2.0 * hi * lo;
            let old = csum;
            csum += x;
            frac2 += (old - csum) + x;
            frac3 += lo * lo;
        }
        let h = (csum - 1.0 + (frac1 + frac2 + frac3)).sqrt();
        let x = h;
        let t = x * T27;
        let hi = t - (t - x);
        let lo = x - hi;
        let x = -hi * hi;
        let old = csum;
        csum += x;
        frac1 += (old - csum) + x;
        let x = -2.0 * hi * lo;
        let old = csum;
        csum += x;
        frac2 += (old - csum) + x;
        let x = -lo * lo;
        let old = csum;
        csum += x;
        frac3 += (old - csum) + x;
        let x = csum - 1.0 + (frac1 + frac2 + frac3);
        return (h + x / (2.0 * h)) / scale;
    }
    // max_e < -1023 (both coordinates subnormal): 3.11 divides by max instead of scaling
    let (mut csum, mut frac) = (1.0f64, 0.0f64);
    for &c in &v {
        let x = c / max;
        let x = x * x;
        let old = csum;
        csum += x;
        frac += (old - csum) + x;
    }
    max * (csum - 1.0 + frac).sqrt()
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Hypot {
    Py311,
    Py312,
}

#[inline]
fn hypot(h: Hypot, x: f64, y: f64) -> f64 {
    match h {
        Hypot::Py311 => hypot_311(x, y),
        Hypot::Py312 => hypot_312(x, y),
    }
}

/// What `assess_pair` reads from one detection, read the way it reads them (`association_model.pair_inputs`).
#[derive(Clone, Copy)]
pub struct Det {
    pub ra: f64,
    pub dec: f64,
    pub epoch: Option<f64>,
    pub pmra: Option<f64>,
    pub pmdec: Option<f64>,
    pub pmra_error: Option<f64>,
    pub pmdec_error: Option<f64>,
    pub poserr: f64,
    pub psf: Option<f64>,
    pub max_radius: f64,
    /// AllWISE with the `allwise_raw` switch: no PSF/6 floor
    pub no_psf_floor: bool,
}

/// `propagate_linear`
fn propagate_linear(h: Hypot, ra_deg: f64, dec_deg: f64, pmra: f64, pmdec: f64, from_epoch: f64, to_epoch: f64) -> (f64, f64) {
    let dt = to_epoch - from_epoch;
    let (a, d) = (radians(ra_deg), radians(dec_deg));
    let k = radians(1.0 / 3.6e6) * dt;
    let (ue, un) = (pmra * k, pmdec * k);
    let (sa, ca, sd, cd) = (a.sin(), a.cos(), d.sin(), d.cos());
    let x = cd * ca - ue * sa - un * sd * ca;
    let y = cd * sa + ue * ca - un * sd * sa;
    let z = sd + un * cd;
    let ra = py_mod(degrees(py_atan2(y, x)), 360.0);
    let dec = degrees(py_atan2(z, hypot(h, x, y)));
    (ra, dec)
}

/// `sep_arcsec`
fn sep_arcsec(ra1: f64, dec1: f64, ra2: f64, dec2: f64) -> f64 {
    let dra = radians(py_mod(ra2 - ra1 + 180.0, 360.0) - 180.0);
    let (d1, d2) = (radians(dec1), radians(dec2));
    let a = py_square(((d2 - d1) / 2.0).sin()) + d1.cos() * d2.cos() * py_square((dra / 2.0).sin());
    degrees(2.0 * py_min(1.0, py_max(0.0, a).sqrt()).asin()) * 3600.0
}

/// `effective_sigma_arcsec(det, target_epoch)`
fn effective_sigma(h: Hypot, det: &Det, target_epoch: Option<f64>) -> f64 {
    let mut pos = py_max(det.poserr, 0.02);
    if let Some(psf) = det.psf {
        if !det.no_psf_floor {
            pos = py_max(pos, psf / 6.0);
        }
    }
    if let (Some(t), Some(e)) = (target_epoch, det.epoch) {
        if det.pmra_error.is_some() || det.pmdec_error.is_some() {
            let pm_sigma = py_max(det.pmra_error.unwrap_or(0.0), det.pmdec_error.unwrap_or(0.0)) * (t - e).abs() / 1000.0;
            pos = hypot(h, pos, pm_sigma);
        }
    }
    pos
}

pub struct PairResult {
    pub likelihood_ratio: Option<f64>,
    pub posterior: f64,
    pub accepted: bool,
    pub separation: f64,
    pub comparison_epoch: Option<f64>,
    pub propagated: bool,
    pub direction: &'static str,
    pub sigma: f64,
    pub radius: f64,
    pub norm: f64,
    pub positional: f64,
    pub chance: Option<f64>,
    pub score: f64,
}

/// `assess_pair(a, b, density)`
pub fn assess_pair(h: Hypot, a: &Det, b: &Det, density: Option<f64>) -> PairResult {
    // comparison_positions
    let (mut ara, mut ade, mut bra, mut bde) = (a.ra, a.dec, b.ra, b.dec);
    let (epoch, propagated, direction) = match (a.epoch, b.epoch, a.pmra, a.pmdec, b.pmra, b.pmdec) {
        (Some(ae), Some(be), Some(pr), Some(pd), _, _) => {
            (ara, ade) = propagate_linear(h, ara, ade, pr, pd, ae, be);
            (Some(be), true, "a_to_b")
        }
        (Some(ae), Some(be), _, _, Some(pr), Some(pd)) => {
            (bra, bde) = propagate_linear(h, bra, bde, pr, pd, be, ae);
            (Some(ae), true, "b_to_a")
        }
        _ => (None, false, "none"),
    };
    let sep = sep_arcsec(ara, ade, bra, bde);
    let sa = effective_sigma(h, a, epoch);
    let sb = effective_sigma(h, b, epoch);
    let sigma = py_max(hypot(h, sa, sb), 0.05);
    let psf = py_max(a.psf.unwrap_or(0.0), b.psf.unwrap_or(0.0)); // `num(...) or 0.0`: 0.0 stays 0.0
    let cap = py_max(a.max_radius, b.max_radius);
    let radius = py_min(cap, py_max(py_max(0.15, 5.0 * sigma), 0.6 * psf));
    let norm = sep / sigma;
    let positional = (-0.5 * norm * norm).exp();
    let chance = match density {
        Some(d) if !(d < 0.0) => Some(1.0 - (-PI * sep * sep * d).exp()),
        _ => None,
    };
    let score = match chance {
        Some(p) => positional * (1.0 - p),
        None => positional,
    };
    let accepted = sep <= radius && chance.map_or(true, |p| p <= 0.25) && score >= 1e-5;
    let density_l = positional / (2.0 * PI * sigma * sigma);
    let (posterior, lr) = match density {
        Some(d) if d > 0.0 => (density_l / (density_l + d), Some(density_l / d)),
        _ => (positional, None),
    };
    PairResult {
        likelihood_ratio: lr,
        posterior,
        accepted,
        separation: sep,
        comparison_epoch: epoch,
        propagated,
        direction,
        sigma,
        radius,
        norm,
        positional,
        chance,
        score,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn python_float_semantics() {
        assert_eq!(py_mod(-1.0, 360.0), 359.0);
        assert_eq!(py_mod(360.0, 360.0).to_bits(), 0.0f64.to_bits());
        assert_eq!(py_mod(-0.0, 360.0).to_bits(), 0.0f64.to_bits());
        assert!(py_max(f64::NAN, 1.0).is_nan());
        assert_eq!(py_max(1.0, f64::NAN), 1.0);
        assert_eq!(hypot_312(3.0, 4.0), 5.0);
        assert_eq!(hypot_311(3.0, 4.0), 5.0);
        assert_eq!(frexp_exp(1.0), 1);
        assert_eq!(frexp_exp(0.75), 0);
        assert_eq!(frexp_exp(5e-324), -1073);
    }
}
