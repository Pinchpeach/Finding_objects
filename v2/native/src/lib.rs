//! Compiled kernels of the v2 pipeline.
//!
//! Every stage of the pipeline hands the next one a CSV table of ~2,300 columns (one per catalogue field), and on a
//! dense cone writing those tables was ~65 % of the compute time (2026-12-21 profile, WORK_REPORT_2026-12-21_native.md):
//! pandas formats the float columns with numpy's Dragon4 and walks the frame in chunks of 100000 / n_columns rows.
//! `write_csv` writes the same bytes as `DataFrame.to_csv(path, index=False)` with the default dialect
//! (sep ",", na_rep "", QUOTE_MINIMAL, doublequote, quotechar '"'), so the switch changes no output.
//!
//! What the Python side (`Preprocess/table_io.py::write_table`) hands over, per column:
//!   * a contiguous float64 buffer (numpy float64 columns): formatted here like `numpy.ndarray.astype(str)`,
//!     which is what pandas does for float blocks; NaN is the empty field (pandas masks it with na_rep "");
//!   * a list of str (every other supported dtype): already the text the csv module would write
//!     (None / NA -> "", otherwise `str(value)`), quoted here.
//! A field holding "\r" or "\n" makes `write_csv` return False before the file is opened: the csv module's
//! treatment of a bare "\r" changed between CPython releases, so those (rare) tables go back to pandas.

use pyo3::buffer::PyBuffer;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyList, PyTuple};
use pyo3::IntoPyObjectExt;

pub mod pair;
use rayon::prelude::*;
use std::io::Write as _;

/// Append the text numpy gives a float64 (`str(np.float64(x))`, which equals Python's `repr(float(x))`):
/// the shortest digits that read back to the same double (an exact tie between two shortest candidates goes to the
/// even digit, as in David Gay's dtoa that CPython and numpy use; Rust's own `{:e}` rounds such ties up, which made
/// 708 of 3 million random doubles differ, hence Ryu), positional for 1e-4 <= |x| < 1e16 (with ".0" when the number
/// is whole), otherwise d[.ddd]e±XX with at least two exponent digits.
pub fn push_float(out: &mut Vec<u8>, x: f64, ryu_buf: &mut ryu::Buffer) {
    if x.is_nan() {
        out.extend_from_slice(b"nan");
        return;
    }
    if x.is_infinite() {
        out.extend_from_slice(if x < 0.0 { b"-inf" } else { b"inf" });
        return;
    }
    if x.is_sign_negative() {
        out.push(b'-');
    }
    if x == 0.0 {
        out.extend_from_slice(b"0.0");
        return;
    }
    // Ryu's text (e.g. "1.5e-7", "0.3", "123.0", "1e16") -> significant digits and the decimal exponent of the first.
    let text = ryu_buf.format_finite(x.abs()).as_bytes();
    let (mant, exp_part) = match text.iter().position(|&c| c == b'e' || c == b'E') {
        Some(k) => (&text[..k], Some(&text[k + 1..])),
        None => (text, None),
    };
    let mut e10: i32 = match exp_part {
        Some(t) => std::str::from_utf8(t).expect("ASCII").parse().expect("Ryu exponent is an integer"),
        None => 0,
    };
    let mut digits = [0u8; 40];
    let mut n = 0usize;
    let mut int_digits: i32 = 0; // digits before the point in the mantissa text
    let mut seen_point = false;
    for &c in mant {
        if c == b'.' {
            seen_point = true;
            continue;
        }
        if !seen_point {
            int_digits += 1;
        }
        if n == 0 && c == b'0' {
            // a leading zero (before or after the point) moves the first significant digit one place to the right
            int_digits -= 1;
            continue;
        }
        digits[n] = c;
        n += 1;
    }
    while n > 1 && digits[n - 1] == b'0' {
        n -= 1;
    }
    // value = 0.d1d2... * 10^(int_digits + e10)  ->  first digit at 10^(int_digits + e10 - 1)
    e10 += int_digits - 1;
    let exp = e10;
    let digits = &digits[..n];
    let n = n as i32;
    if (-4..16).contains(&exp) {
        if exp >= 0 {
            let int_len = exp + 1;
            if n <= int_len {
                out.extend_from_slice(digits);
                for _ in 0..(int_len - n) {
                    out.push(b'0');
                }
                out.extend_from_slice(b".0");
            } else {
                let k = int_len as usize;
                out.extend_from_slice(&digits[..k]);
                out.push(b'.');
                out.extend_from_slice(&digits[k..]);
            }
        } else {
            out.extend_from_slice(b"0.");
            for _ in 0..(-exp - 1) {
                out.push(b'0');
            }
            out.extend_from_slice(digits);
        }
    } else {
        out.push(digits[0]);
        if n > 1 {
            out.push(b'.');
            out.extend_from_slice(&digits[1..]);
        }
        out.push(b'e');
        out.push(if exp < 0 { b'-' } else { b'+' });
        // at least two exponent digits (|exp| <= 324)
        let a = exp.unsigned_abs();
        if a >= 100 {
            out.push(b'0' + (a / 100) as u8);
        }
        out.push(b'0' + ((a / 10) % 10) as u8);
        out.push(b'0' + (a % 10) as u8);
    }
}

/// One formatted column: the bytes of every cell back to back and where each cell ends.
struct Column {
    buf: Vec<u8>,
    ends: Vec<usize>,
}

impl Column {
    fn cell(&self, i: usize) -> &[u8] {
        let start = if i == 0 { 0 } else { self.ends[i - 1] };
        &self.buf[start..self.ends[i]]
    }
}

enum Source {
    Float(Vec<f64>),
    Text(Vec<String>),
}

/// csv.QUOTE_MINIMAL with doublequote: quote when the field holds the delimiter or the quote character.
/// ("\r" / "\n" never reach this point; see the module comment.)
fn push_text(out: &mut Vec<u8>, s: &str) {
    let b = s.as_bytes();
    if b.iter().any(|&c| c == b',' || c == b'"') {
        out.push(b'"');
        for &c in b {
            if c == b'"' {
                out.push(b'"');
            }
            out.push(c);
        }
        out.push(b'"');
    } else {
        out.extend_from_slice(b);
    }
}

fn has_line_break(s: &str) -> bool {
    s.bytes().any(|c| c == b'\n' || c == b'\r')
}

fn format_column(src: &Source) -> Column {
    let mut scratch = ryu::Buffer::new();
    match src {
        Source::Float(v) => {
            let mut buf = Vec::with_capacity(v.len() * 8);
            let mut ends = Vec::with_capacity(v.len());
            for &x in v {
                if !x.is_nan() {
                    push_float(&mut buf, x, &mut scratch);
                }
                ends.push(buf.len());
            }
            Column { buf, ends }
        }
        Source::Text(v) => {
            let mut buf = Vec::with_capacity(v.iter().map(|s| s.len()).sum::<usize>() + v.len());
            let mut ends = Vec::with_capacity(v.len());
            for s in v {
                push_text(&mut buf, s);
                ends.push(buf.len());
            }
            Column { buf, ends }
        }
    }
}

/// The csv module writes a record that is one empty field as `""` (so that it is not read back as no record).
fn push_record_end(out: &mut Vec<u8>, record_start: usize, n_fields: usize, lineterminator: &[u8]) {
    if n_fields == 1 && out.len() == record_start {
        out.extend_from_slice(b"\"\"");
    }
    out.extend_from_slice(lineterminator);
}

fn assemble(header: &[String], cols: &[Column], n_rows: usize, lineterminator: &[u8]) -> Vec<u8> {
    let total: usize = cols.iter().map(|c| c.buf.len()).sum::<usize>() + n_rows * (cols.len() + lineterminator.len());
    let mut out = Vec::with_capacity(total + 64 * header.len());
    let start = out.len();
    for (j, h) in header.iter().enumerate() {
        if j > 0 {
            out.push(b',');
        }
        push_text(&mut out, h);
    }
    push_record_end(&mut out, start, header.len(), lineterminator);
    for i in 0..n_rows {
        let start = out.len();
        for (j, c) in cols.iter().enumerate() {
            if j > 0 {
                out.push(b',');
            }
            out.extend_from_slice(c.cell(i));
        }
        push_record_end(&mut out, start, cols.len(), lineterminator);
    }
    out
}

/// Pure-Rust entry point (also used by the Rust tests): the bytes of the whole table, or None when a text field
/// holds a line break (the caller then falls back to pandas).
fn render(header: &[String], sources: &[Source], lineterminator: &[u8]) -> Result<Option<Vec<u8>>, String> {
    if header.len() != sources.len() {
        return Err(format!("{} header labels for {} columns", header.len(), sources.len()));
    }
    if header.iter().any(|h| has_line_break(h)) {
        return Ok(None);
    }
    let n_rows = match sources.first() {
        None => 0,
        Some(Source::Float(v)) => v.len(),
        Some(Source::Text(v)) => v.len(),
    };
    for s in sources {
        let n = match s {
            Source::Float(v) => v.len(),
            Source::Text(v) => {
                if v.iter().any(|x| has_line_break(x)) {
                    return Ok(None);
                }
                v.len()
            }
        };
        if n != n_rows {
            return Err(format!("columns of different lengths ({n} and {n_rows})"));
        }
    }
    let cols: Vec<Column> = sources.par_iter().map(format_column).collect();
    Ok(Some(assemble(header, &cols, n_rows, lineterminator)))
}

/// Write `columns` under `header` to `path` with the bytes of `DataFrame.to_csv(path, index=False)`.
/// Each column is a float64 buffer or a list of str (see the module comment). Returns False, without touching the
/// file, when a field holds a line break.
#[pyfunction]
#[pyo3(signature = (path, header, columns, lineterminator))]
fn write_csv(py: Python<'_>, path: &str, header: Vec<String>, columns: &Bound<'_, PyList>, lineterminator: &str) -> PyResult<bool> {
    if lineterminator != "\n" && lineterminator != "\r\n" {
        return Err(PyValueError::new_err("lineterminator must be \\n or \\r\\n"));
    }
    let mut sources = Vec::with_capacity(columns.len());
    for item in columns.iter() {
        if let Ok(list) = item.downcast::<PyList>() {
            sources.push(Source::Text(list.extract::<Vec<String>>()?));
        } else {
            let buf: PyBuffer<f64> = PyBuffer::get(&item)?;
            if buf.dimensions() != 1 {
                return Err(PyValueError::new_err("float columns must be one-dimensional"));
            }
            sources.push(Source::Float(buf.to_vec(py)?));
        }
    }
    let lt = lineterminator.as_bytes().to_vec();
    let path = path.to_owned();
    py.allow_threads(move || -> PyResult<bool> {
        let bytes = match render(&header, &sources, &lt).map_err(PyValueError::new_err)? {
            None => return Ok(false),
            Some(b) => b,
        };
        let mut f = std::fs::File::create(&path)?;
        f.write_all(&bytes)?;
        f.flush()?;
        Ok(true)
    })
}

/// The text `write_csv` gives each value of a float64 buffer (NaN as "nan"); for the equivalence tests.
#[pyfunction]
fn format_floats(py: Python<'_>, values: &Bound<'_, PyAny>) -> PyResult<Vec<String>> {
    let buf: PyBuffer<f64> = PyBuffer::get(values)?;
    let v = buf.to_vec(py)?;
    let mut scratch = ryu::Buffer::new();
    Ok(v
        .iter()
        .map(|&x| {
            let mut b = Vec::with_capacity(24);
            push_float(&mut b, x, &mut scratch);
            String::from_utf8(b).expect("ASCII")
        })
        .collect())
}

/// One column of `records`: float64 values, or the Python objects pandas would put in the dicts (already boxed).
enum RecordColumn<'py> {
    Float(Vec<f64>),
    Objects(Bound<'py, PyList>),
}

/// `df.to_dict("records")` from columns (`table_io.records`): one dict per row, keys in column order.  A float64 column
/// is a 1-D buffer and gives Python floats (what `ndarray.item` gives pandas); every other column is a list of the
/// objects pandas puts in the dicts.  Building the dicts here skips the per-row tuples and the intermediate float lists.
#[pyfunction]
fn records<'py>(py: Python<'py>, names: &Bound<'py, PyList>, columns: &Bound<'py, PyList>, n_rows: usize) -> PyResult<Bound<'py, PyList>> {
    if names.len() != columns.len() {
        return Err(PyValueError::new_err("one name per column"));
    }
    let mut cols = Vec::with_capacity(columns.len());
    for item in columns.iter() {
        let col = if let Ok(list) = item.downcast::<PyList>() {
            RecordColumn::Objects(list.clone())
        } else {
            let buf: PyBuffer<f64> = PyBuffer::get(&item)?;
            if buf.dimensions() != 1 {
                return Err(PyValueError::new_err("float columns must be 1-D"));
            }
            RecordColumn::Float(buf.to_vec(py)?)
        };
        let len = match &col {
            RecordColumn::Float(v) => v.len(),
            RecordColumn::Objects(l) => l.len(),
        };
        if len != n_rows {
            return Err(PyValueError::new_err("every column must have n_rows values"));
        }
        cols.push(col);
    }
    let keys: Vec<Bound<'py, PyAny>> = names.iter().collect();
    let out = PyList::empty(py);
    for i in 0..n_rows {
        let row = PyDict::new(py);
        for (key, col) in keys.iter().zip(&cols) {
            match col {
                RecordColumn::Float(v) => row.set_item(key, v[i])?,
                RecordColumn::Objects(l) => row.set_item(key, l.get_item(i)?)?,
            }
        }
        out.append(row)?;
    }
    Ok(out)
}

/// The values `association_model.assess_pair` reads from one detection, read once (`association_model.pair_inputs`):
/// (ra, dec, ref_epoch, pmra, pmdec, pmra_error, pmdec_error, poserr_arcsec, psf_fwhm_arcsec, max_radius_arcsec,
/// no_psf_floor), None where the Python code has None.
type DetTuple = (f64, f64, Option<f64>, Option<f64>, Option<f64>, Option<f64>, Option<f64>, f64, Option<f64>, f64, bool);

#[pyclass(frozen, module = "fo_native")]
struct PairInputs {
    det: pair::Det,
}

#[pymethods]
impl PairInputs {
    #[new]
    fn new(t: DetTuple) -> Self {
        let (ra, dec, epoch, pmra, pmdec, pmra_error, pmdec_error, poserr, psf, max_radius, no_psf_floor) = t;
        PairInputs {
            det: pair::Det { ra, dec, epoch, pmra, pmdec, pmra_error, pmdec_error, poserr, psf, max_radius, no_psf_floor },
        }
    }
}

/// `assess_pair(a, b, density)` of association_model.py; returns the values of its dict in its key order.
/// `hypot_version` names CPython's `math.hypot` algorithm to reproduce (311 or 312 for 3.12 and later).
#[pyfunction]
#[pyo3(signature = (a, b, density, hypot_version))]
fn assess_pair<'py>(py: Python<'py>, a: &PairInputs, b: &PairInputs, density: Option<f64>, hypot_version: u32) -> PyResult<Bound<'py, PyTuple>> {
    let h = match hypot_version {
        311 => pair::Hypot::Py311,
        312 => pair::Hypot::Py312,
        v => return Err(PyValueError::new_err(format!("no copy of the math.hypot algorithm of version {v}"))),
    };
    let r = pair::assess_pair(h, &a.det, &b.det, density);
    let items: [PyObject; 13] = [
        r.likelihood_ratio.into_py_any(py)?,
        r.posterior.into_py_any(py)?,
        r.accepted.into_py_any(py)?,
        r.separation.into_py_any(py)?,
        r.comparison_epoch.into_py_any(py)?,
        r.propagated.into_py_any(py)?,
        r.direction.into_py_any(py)?,
        r.sigma.into_py_any(py)?,
        r.radius.into_py_any(py)?,
        r.norm.into_py_any(py)?,
        r.positional.into_py_any(py)?,
        r.chance.into_py_any(py)?,
        r.score.into_py_any(py)?,
    ];
    PyTuple::new(py, items)
}

#[pymodule]
fn fo_native(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", env!("CARGO_PKG_VERSION"))?;
    m.add_function(wrap_pyfunction!(write_csv, m)?)?;
    m.add_function(wrap_pyfunction!(format_floats, m)?)?;
    m.add_function(wrap_pyfunction!(assess_pair, m)?)?;
    m.add_function(wrap_pyfunction!(records, m)?)?;
    m.add_class::<PairInputs>()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn f(x: f64) -> String {
        let mut b = Vec::new();
        let mut s = ryu::Buffer::new();
        push_float(&mut b, x, &mut s);
        String::from_utf8(b).unwrap()
    }

    #[test]
    fn float_text_matches_python_repr() {
        let cases: &[(f64, &str)] = &[
            (1e16, "1e+16"),
            (1e-5, "1e-05"),
            (1e-4, "0.0001"),
            (123.0, "123.0"),
            (-0.0, "-0.0"),
            (0.0, "0.0"),
            (f64::INFINITY, "inf"),
            (f64::NEG_INFINITY, "-inf"),
            (5e-324, "5e-324"),
            (f64::MAX, "1.7976931348623157e+308"),
            (0.1 + 0.2, "0.30000000000000004"),
            (1e15, "1000000000000000.0"),
            (9999999999999998.0, "9999999999999998.0"),
            (1.5e-7, "1.5e-07"),
            (-2.5e100, "-2.5e+100"),
            (12.345, "12.345"),
            (0.00012, "0.00012"),
            (1234567.0, "1234567.0"),
        ];
        for &(x, want) in cases {
            assert_eq!(f(x), want, "{x:e}");
        }
    }

    #[test]
    fn quoting_and_empty_single_field() {
        let header = vec!["a".to_string()];
        let src = vec![Source::Text(vec!["".into(), "x,y".into(), "q\"".into()])];
        let out = render(&header, &src, b"\n").unwrap().unwrap();
        assert_eq!(String::from_utf8(out).unwrap(), "a\n\"\"\n\"x,y\"\n\"q\"\"\"\n");
        let src = vec![Source::Text(vec!["a\rb".into()])];
        assert!(render(&header, &src, b"\n").unwrap().is_none());
    }
}
