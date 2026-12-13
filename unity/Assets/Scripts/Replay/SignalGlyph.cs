// Small vector drawing of a signal state for the panel and the legend. The shapes are the same as the
// ground marks in the scene (ReplayVisuals.MarkMesh), so the panel also works as their legend.
using UnityEngine;
using UnityEngine.UIElements;

namespace BlindingLights.Replay
{
    public class SignalGlyph : VisualElement
    {
        // Panel colours: lighter than the lamps so they stay readable on the dark panel. Shape and text carry the state too.
        public static readonly Color Green = new Color32(0x4A, 0xDE, 0x80, 0xFF);
        public static readonly Color Yellow = new Color32(0xFF, 0xD1, 0x66, 0xFF);
        public static readonly Color Red = new Color32(0xFF, 0x7B, 0x7B, 0xFF);
        public static readonly Color Neutral = new Color32(0xC9, 0xD4, 0xE5, 0xFF);

        private char _state = '?';

        /// <summary>TLS state character; '*' = links differ, '-' = no link (nothing drawn), other = no data.</summary>
        public char State
        {
            get => _state;
            set { if (_state == value) return; _state = value; MarkDirtyRepaint(); }
        }

        public SignalGlyph(char state = '?')
        {
            _state = state;
            AddToClassList("glyph");
            pickingMode = PickingMode.Ignore;
            generateVisualContent += Draw;
        }

        public static Color ColorOf(char c)
        {
            switch (c)
            {
                case 'G': case 'g': return Green;
                case 'y': case 'Y': return Yellow;
                case 'r': case 'R': return Red;
                default: return Neutral;
            }
        }

        private void Draw(MeshGenerationContext ctx)
        {
            Rect r = contentRect;
            if (r.width < 2f || r.height < 2f || _state == '-') return;
            var p = ctx.painter2D;
            p.fillColor = p.strokeColor = ColorOf(_state);
            p.lineWidth = Mathf.Max(2f, r.width * 0.14f);
            p.lineJoin = LineJoin.Miter;
            float w = r.width, h = r.height, m = p.lineWidth;
            p.BeginPath();
            switch (_state)
            {
                case 'G':
                    Poly(p, new Vector2(w * 0.5f, 0f), new Vector2(w, h), new Vector2(0f, h));
                    p.Fill();
                    break;
                case 'g':
                    Poly(p, new Vector2(w * 0.5f, m), new Vector2(w - m, h - m * 0.5f), new Vector2(m, h - m * 0.5f));
                    p.Stroke();
                    break;
                case 'y': case 'Y':
                    Poly(p, new Vector2(w * 0.5f, 0f), new Vector2(w, h * 0.5f), new Vector2(w * 0.5f, h), new Vector2(0f, h * 0.5f));
                    p.Fill();
                    break;
                case 'r': case 'R':
                    Poly(p, new Vector2(0f, h * 0.3f), new Vector2(w, h * 0.3f), new Vector2(w, h * 0.7f), new Vector2(0f, h * 0.7f));
                    p.Fill();
                    break;
                default: // mixed / unknown: ring
                    p.Arc(new Vector2(w * 0.5f, h * 0.5f), w * 0.5f - m, Angle.Degrees(0f), Angle.Degrees(360f));
                    p.Stroke();
                    break;
            }
        }

        private static void Poly(Painter2D p, params Vector2[] points)
        {
            p.MoveTo(points[0]);
            for (int i = 1; i < points.Length; i++) p.LineTo(points[i]);
            p.ClosePath();
        }
    }
}
