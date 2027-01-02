//! Pictures in RGB or RGBA, compressed here: it needs no library.

use std::collections::HashMap;

fn crc(data: &[u8]) -> u32 {
    !data.iter().fold(!0u32, |c, b| (0..8).fold(c ^ u32::from(*b), |c, _| if c & 1 == 1 { 0xEDB8_8320 ^ (c >> 1) } else { c >> 1 }))
}

struct Bits {
    out: Vec<u8>,
    held: u64,
    many: u32,
}
impl Bits {
    fn put(&mut self, v: u32, n: u32) {
        self.held |= u64::from(v) << self.many;
        self.many += n;
        while self.many >= 8 {
            self.out.push(self.held as u8);
            self.held >>= 8;
            self.many -= 8;
        }
    }
    /// The codes of deflate go with their first bit first
    fn code(&mut self, v: u32, n: u32) {
        self.put(v.reverse_bits() >> (32 - n), n);
    }
    fn symbol(&mut self, s: u32) {
        match s {
            0..=143 => self.code(0x30 + s, 8),
            144..=255 => self.code(0x190 + s - 144, 9),
            256..=279 => self.code(s - 256, 7),
            _ => self.code(0xC0 + s - 280, 8),
        }
    }
}

/// Number and extra bits for a length (base 3) or a distance (base 1), which grow in groups
fn group(v: u32, each: u32) -> (u32, u32, u32) {
    if v < each * 2 {
        return (v, 0, 0);
    }
    let bits = v.ilog2() - each.ilog2();
    ((bits + 1) * each + (v >> bits) - each, v & ((1 << bits) - 1), bits)
}

fn squeeze(raw: &[u8]) -> Vec<u8> {
    let mut b = Bits { out: vec![0x78, 0x9C], held: 0, many: 0 };
    b.put(0b011, 3); // one block, with the usual codes
    let mut last: HashMap<[u8; 4], usize> = HashMap::new();
    let mut i = 0;
    while i < raw.len() {
        let mut long = 0;
        if let Some(k) = raw.get(i..i + 4).and_then(|k| <[u8; 4]>::try_from(k).ok()) {
            if let Some(j) = last.insert(k, i).filter(|j| i - j <= 32768) {
                long = raw[i..].iter().zip(&raw[j..]).take(258).take_while(|(a, b)| a == b).count();
                let (s, extra, n) = if long == 258 { (28, 0, 0) } else { group(long as u32 - 3, 4) };
                b.symbol(257 + s);
                b.put(extra, n);
                let (s, extra, n) = group((i - j) as u32 - 1, 2);
                b.code(s, 5);
                b.put(extra, n);
            }
        }
        if long == 0 {
            b.symbol(u32::from(raw[i]));
            long = 1;
        }
        i += long;
    }
    b.symbol(256);
    b.put(0, 7);
    let (x, y) = raw.iter().fold((1u32, 0u32), |(x, y), v| {
        let x = (x + u32::from(*v)) % 65521;
        (x, (y + x) % 65521)
    });
    b.out.extend((y << 16 | x).to_be_bytes());
    b.out
}

pub fn write(ink: &[u8], wide: usize, high: usize) -> Vec<u8> {
    let each = ink.len() / (wide * high).max(1); // 3, or 4 with what is clear
    let raw: Vec<u8> = ink.chunks_exact(wide * each).flat_map(|row| std::iter::once(&0u8).chain(row)).copied().collect();
    let mut head = vec![];
    head.extend((wide as u32).to_be_bytes());
    head.extend((high as u32).to_be_bytes());
    head.extend([8, if each == 4 { 6 } else { 2 }, 0, 0, 0]);
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    for (kind, data) in [(b"IHDR", head), (b"IDAT", squeeze(&raw)), (b"IEND", vec![])] {
        out.extend((data.len() as u32).to_be_bytes());
        let from = out.len();
        out.extend(kind);
        out.extend(data);
        let sum = crc(&out[from..]);
        out.extend(sum.to_be_bytes());
    }
    out
}
