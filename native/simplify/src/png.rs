//! An RGBA picture without compression: it is read once and thrown away.

fn crc(data: &[u8]) -> u32 {
    !data.iter().fold(!0u32, |mut c, b| {
        c ^= u32::from(*b);
        for _ in 0..8 {
            c = if c & 1 == 1 { 0xEDB8_8320 ^ (c >> 1) } else { c >> 1 };
        }
        c
    })
}

fn chunk(out: &mut Vec<u8>, kind: &[u8; 4], data: &[u8]) {
    out.extend((data.len() as u32).to_be_bytes());
    let from = out.len();
    out.extend(kind);
    out.extend(data);
    let sum = crc(&out[from..]);
    out.extend(sum.to_be_bytes());
}

pub fn write(rgba: &[u8], wide: usize, high: usize) -> Vec<u8> {
    let raw: Vec<u8> = rgba.chunks_exact(wide * 4).flat_map(|row| std::iter::once(&0u8).chain(row)).copied().collect();
    let mut z = vec![0x78, 0x01];
    let many = raw.chunks(65535).count();
    for (i, c) in raw.chunks(65535).enumerate() {
        z.push(u8::from(i + 1 == many));
        z.extend((c.len() as u16).to_le_bytes());
        z.extend((!(c.len() as u16)).to_le_bytes());
        z.extend(c);
    }
    let (a, b) = raw.iter().fold((1u32, 0u32), |(a, b), v| {
        let a = (a + u32::from(*v)) % 65521;
        (a, (b + a) % 65521)
    });
    z.extend((b << 16 | a).to_be_bytes());
    let mut head = vec![];
    head.extend((wide as u32).to_be_bytes());
    head.extend((high as u32).to_be_bytes());
    head.extend([8, 6, 0, 0, 0]);
    let mut out = b"\x89PNG\r\n\x1a\n".to_vec();
    chunk(&mut out, b"IHDR", &head);
    chunk(&mut out, b"IDAT", &z);
    chunk(&mut out, b"IEND", &[]);
    out
}
