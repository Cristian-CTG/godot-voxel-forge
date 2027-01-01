//! The little JSON that this program reads.

pub enum Json {
    Null,
    Bool(bool),
    Num(f64),
    Str(String),
    List(Vec<Json>),
    Map(Vec<(String, Json)>),
}

impl Json {
    pub fn get(&self, key: &str) -> Option<&Json> {
        match self {
            Json::Map(m) => m.iter().find(|(k, _)| k == key).map(|(_, v)| v),
            _ => None,
        }
    }
    pub fn need(&self, key: &str) -> Result<&Json, String> {
        self.get(key).ok_or_else(|| format!("'{key}' is missing"))
    }
    pub fn num(&self) -> Result<f64, String> {
        match self {
            Json::Num(n) => Ok(*n),
            _ => Err("a number was expected".into()),
        }
    }
    pub fn text(&self) -> Result<&str, String> {
        match self {
            Json::Str(s) => Ok(s),
            _ => Err("a text was expected".into()),
        }
    }
    pub fn list(&self) -> Result<&[Json], String> {
        match self {
            Json::List(l) => Ok(l),
            _ => Err("a list was expected".into()),
        }
    }
    /// Missing, null, false, 0 and empty count as not given
    pub fn given(&self, key: &str) -> Option<&Json> {
        self.get(key).filter(|v| match v {
            Json::Null | Json::Bool(false) => false,
            Json::Num(n) => *n != 0.0,
            Json::List(l) => !l.is_empty(),
            _ => true,
        })
    }
}

pub fn parse(text: &str) -> Result<Json, String> {
    let mut r = Reader { b: text.as_bytes(), at: 0 };
    let v = r.value(0)?;
    r.space();
    if r.at == r.b.len() { Ok(v) } else { Err(r.wrong()) }
}

struct Reader<'a> {
    b: &'a [u8],
    at: usize,
}

impl Reader<'_> {
    fn wrong(&self) -> String {
        format!("the JSON is wrong at byte {}", self.at)
    }
    fn space(&mut self) {
        while self.b.get(self.at).is_some_and(u8::is_ascii_whitespace) {
            self.at += 1;
        }
    }
    fn eat(&mut self, c: u8) -> bool {
        self.space();
        let yes = self.b.get(self.at) == Some(&c);
        self.at += usize::from(yes);
        yes
    }
    fn word(&mut self, w: &str, v: Json) -> Result<Json, String> {
        if self.b[self.at..].starts_with(w.as_bytes()) {
            self.at += w.len();
            Ok(v)
        } else {
            Err(self.wrong())
        }
    }
    fn value(&mut self, deep: usize) -> Result<Json, String> {
        self.space();
        if deep > 64 {
            return Err("the JSON is too deep".into());
        }
        match self.b.get(self.at) {
            Some(b'{') => {
                self.at += 1;
                let mut m = vec![];
                if self.eat(b'}') {
                    return Ok(Json::Map(m));
                }
                loop {
                    self.space();
                    let k = self.string()?;
                    if !self.eat(b':') {
                        return Err(self.wrong());
                    }
                    m.push((k, self.value(deep + 1)?));
                    if self.eat(b'}') {
                        return Ok(Json::Map(m));
                    }
                    if !self.eat(b',') {
                        return Err(self.wrong());
                    }
                }
            }
            Some(b'[') => {
                self.at += 1;
                let mut l = vec![];
                if self.eat(b']') {
                    return Ok(Json::List(l));
                }
                loop {
                    l.push(self.value(deep + 1)?);
                    if self.eat(b']') {
                        return Ok(Json::List(l));
                    }
                    if !self.eat(b',') {
                        return Err(self.wrong());
                    }
                }
            }
            Some(b'"') => self.string().map(Json::Str),
            Some(b't') => self.word("true", Json::Bool(true)),
            Some(b'f') => self.word("false", Json::Bool(false)),
            Some(b'n') => self.word("null", Json::Null),
            _ => {
                let from = self.at;
                while self.b.get(self.at).is_some_and(|c| c.is_ascii_digit() || b"+-.eE".contains(c)) {
                    self.at += 1;
                }
                let s = std::str::from_utf8(&self.b[from..self.at]).map_err(|_| self.wrong())?;
                s.parse().map(Json::Num).map_err(|_| self.wrong())
            }
        }
    }
    fn hex(&mut self) -> Result<u32, String> {
        let s = self.b.get(self.at..self.at + 4).and_then(|s| std::str::from_utf8(s).ok()).ok_or_else(|| self.wrong())?;
        self.at += 4;
        u32::from_str_radix(s, 16).map_err(|_| self.wrong())
    }
    fn string(&mut self) -> Result<String, String> {
        if self.b.get(self.at) != Some(&b'"') {
            return Err(self.wrong());
        }
        self.at += 1;
        let mut out = vec![];
        loop {
            let c = *self.b.get(self.at).ok_or_else(|| self.wrong())?;
            self.at += 1;
            match c {
                b'"' => return String::from_utf8(out).map_err(|_| self.wrong()),
                b'\\' => {
                    let e = *self.b.get(self.at).ok_or_else(|| self.wrong())?;
                    self.at += 1;
                    let c = match e {
                        b'n' => '\n',
                        b't' => '\t',
                        b'r' => '\r',
                        b'b' => '\u{8}',
                        b'f' => '\u{c}',
                        b'u' => {
                            let mut v = self.hex()?;
                            if (0xD800..0xDC00).contains(&v) && self.b[self.at..].starts_with(b"\\u") {
                                self.at += 2;
                                v = 0x10000 + ((v - 0xD800) << 10) + (self.hex()?.wrapping_sub(0xDC00) & 0x3FF);
                            }
                            char::from_u32(v).unwrap_or('\u{FFFD}')
                        }
                        other => other as char,
                    };
                    out.extend_from_slice(c.encode_utf8(&mut [0; 4]).as_bytes());
                }
                _ => out.push(c),
            }
        }
    }
}

pub fn quote(s: &str) -> String {
    let mut o = String::from("\"");
    for c in s.chars() {
        match c {
            '"' | '\\' => {
                o.push('\\');
                o.push(c);
            }
            c if (c as u32) < 32 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o + "\""
}
