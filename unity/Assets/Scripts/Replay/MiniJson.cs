// Minimal JSON reader for the replay files.
// Unity's JsonUtility cannot read nested arrays ([[x,y],...]) or objects used as
// dictionaries ("green_phases": {"0": ...}), both of which the contract uses, so the
// replay files are parsed into plain Dictionary / List / double / string / bool / null.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text;

namespace BlindingLights.Replay
{
    public static class MiniJson
    {
        /// <summary>Parses a JSON document. Objects become Dictionary&lt;string, object&gt;,
        /// arrays List&lt;object&gt;, numbers double, plus string / bool / null.</summary>
        public static object Parse(string json)
        {
            var parser = new Parser(json);
            object value = parser.ParseValue();
            parser.SkipWhitespace();
            if (!parser.AtEnd)
                throw new FormatException($"Unexpected trailing characters at offset {parser.Position}.");
            return value;
        }

        // ---- typed accessors (throw with the key name when the file does not match the contract) ----

        public static Dictionary<string, object> Obj(object o, string what) =>
            o as Dictionary<string, object> ?? throw new FormatException($"'{what}' is not a JSON object.");

        public static List<object> Arr(object o, string what) =>
            o as List<object> ?? throw new FormatException($"'{what}' is not a JSON array.");

        public static object Get(Dictionary<string, object> obj, string key) =>
            obj.TryGetValue(key, out object v) ? v : throw new FormatException($"Missing required key '{key}'.");

        public static object GetOrNull(Dictionary<string, object> obj, string key) =>
            obj.TryGetValue(key, out object v) ? v : null;

        public static string Str(object o, string what)
        {
            if (o is string s) return s;
            if (o is double d) return d.ToString(CultureInfo.InvariantCulture);
            if (o == null) return null;
            throw new FormatException($"'{what}' is not a string.");
        }

        public static double Num(object o, string what) =>
            o is double d ? d : throw new FormatException($"'{what}' is not a number.");

        public static bool Bool(object o, string what) =>
            o is bool b ? b : throw new FormatException($"'{what}' is not a boolean.");

        private sealed class Parser
        {
            private readonly string _s;
            private int _i;

            public Parser(string s) { _s = s; _i = 0; }

            public int Position => _i;
            public bool AtEnd => _i >= _s.Length;

            public void SkipWhitespace()
            {
                while (_i < _s.Length && char.IsWhiteSpace(_s[_i])) _i++;
            }

            public object ParseValue()
            {
                SkipWhitespace();
                if (AtEnd) throw new FormatException("Unexpected end of JSON.");
                char c = _s[_i];
                switch (c)
                {
                    case '{': return ParseObject();
                    case '[': return ParseArray();
                    case '"': return ParseString();
                    case 't': Expect("true"); return true;
                    case 'f': Expect("false"); return false;
                    case 'n': Expect("null"); return null;
                    default:
                        if (c == '-' || (c >= '0' && c <= '9')) return ParseNumber();
                        throw new FormatException($"Unexpected character '{c}' at offset {_i}.");
                }
            }

            private void Expect(string word)
            {
                if (string.CompareOrdinal(_s, _i, word, 0, word.Length) != 0)
                    throw new FormatException($"Expected '{word}' at offset {_i}.");
                _i += word.Length;
            }

            private Dictionary<string, object> ParseObject()
            {
                var obj = new Dictionary<string, object>(StringComparer.Ordinal);
                _i++; // '{'
                SkipWhitespace();
                if (_i < _s.Length && _s[_i] == '}') { _i++; return obj; }
                while (true)
                {
                    SkipWhitespace();
                    if (AtEnd || _s[_i] != '"') throw new FormatException($"Expected object key at offset {_i}.");
                    string key = ParseString();
                    SkipWhitespace();
                    if (AtEnd || _s[_i] != ':') throw new FormatException($"Expected ':' at offset {_i}.");
                    _i++;
                    obj[key] = ParseValue();
                    SkipWhitespace();
                    if (AtEnd) throw new FormatException("Unterminated object.");
                    if (_s[_i] == ',') { _i++; continue; }
                    if (_s[_i] == '}') { _i++; return obj; }
                    throw new FormatException($"Expected ',' or '}}' at offset {_i}.");
                }
            }

            private List<object> ParseArray()
            {
                var list = new List<object>();
                _i++; // '['
                SkipWhitespace();
                if (_i < _s.Length && _s[_i] == ']') { _i++; return list; }
                while (true)
                {
                    list.Add(ParseValue());
                    SkipWhitespace();
                    if (AtEnd) throw new FormatException("Unterminated array.");
                    if (_s[_i] == ',') { _i++; continue; }
                    if (_s[_i] == ']') { _i++; return list; }
                    throw new FormatException($"Expected ',' or ']' at offset {_i}.");
                }
            }

            private string ParseString()
            {
                _i++; // opening quote
                var sb = new StringBuilder();
                while (true)
                {
                    if (AtEnd) throw new FormatException("Unterminated string.");
                    char c = _s[_i++];
                    if (c == '"') return sb.ToString();
                    if (c != '\\') { sb.Append(c); continue; }
                    if (AtEnd) throw new FormatException("Unterminated escape.");
                    char e = _s[_i++];
                    switch (e)
                    {
                        case '"': sb.Append('"'); break;
                        case '\\': sb.Append('\\'); break;
                        case '/': sb.Append('/'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'u':
                            if (_i + 4 > _s.Length) throw new FormatException("Bad \\u escape.");
                            sb.Append((char)int.Parse(_s.Substring(_i, 4), NumberStyles.HexNumber, CultureInfo.InvariantCulture));
                            _i += 4;
                            break;
                        default: throw new FormatException($"Bad escape '\\{e}' at offset {_i}.");
                    }
                }
            }

            private double ParseNumber()
            {
                int start = _i;
                while (_i < _s.Length && "+-0123456789.eE".IndexOf(_s[_i]) >= 0) _i++;
                // Invariant culture: the replay files use '.' as decimal separator regardless of OS locale.
                return double.Parse(_s.Substring(start, _i - start), NumberStyles.Float, CultureInfo.InvariantCulture);
            }
        }
    }
}
