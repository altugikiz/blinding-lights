// Playback actions of ReplayPlayer, used by the on-screen buttons and the keyboard (ReplayHud).
// They only move the playback time; the recorded data is never changed.
using System.Collections.Generic;
using UnityEngine;

namespace BlindingLights.Replay
{
    public partial class ReplayPlayer
    {
        public static readonly float[] SpeedOptions = { 1f, 5f, 20f, 60f };

        // Event reached with JumpToEvent; lets the jump visit several events of the same second one by one.
        private int _eventCursor = -1;

        public bool AtEnd => Data != null && CurrentTime >= Data.T1;

        /// <summary>Play or pause; at the end, start again from the first second.</summary>
        public void TogglePlay()
        {
            if (Data == null) return;
            if (!IsPlaying && AtEnd) SetTime(Data.T0);
            IsPlaying = !IsPlaying;
        }

        /// <summary>Pauses and moves to a whole second, <paramref name="seconds"/> away from the current one.</summary>
        public void StepBy(int seconds)
        {
            if (Data == null) return;
            IsPlaying = false;
            SetTime(Mathf.Floor(CurrentTime) + seconds);
        }

        /// <summary>Next (+1) or previous (-1) speed option; stops at both ends.</summary>
        public void ChangeSpeed(int direction)
        {
            int nearest = 0;
            for (int i = 1; i < SpeedOptions.Length; i++)
                if (Mathf.Abs(SpeedOptions[i] - playbackSpeed) < Mathf.Abs(SpeedOptions[nearest] - playbackSpeed)) nearest = i;
            playbackSpeed = SpeedOptions[Mathf.Clamp(nearest + direction, 0, SpeedOptions.Length - 1)];
        }

        /// <summary>Pauses at the next (+1) or previous (-1) event. Returns its index, or -1 when there is none.</summary>
        public int JumpToEvent(int direction)
        {
            if (Data == null || Data.Events.Count == 0) return -1;
            int now = Mathf.FloorToInt(CurrentTime);
            bool onCursor = _eventCursor >= 0 && _eventCursor < Data.Events.Count && Data.Events[_eventCursor].T == now;
            int target;
            if (onCursor) target = _eventCursor + direction;
            else if (direction > 0) target = LastEventIndexAtOrBefore(now) + 1;
            else target = LastEventIndexAtOrBefore(now - 1);
            if (target < 0 || target >= Data.Events.Count) return -1;

            IsPlaying = false;
            SetTime(Data.Events[target].T);
            _eventCursor = target;
            return target;
        }

        /// <summary>Event to describe at the current time: the one jumped to, else the latest one; -1 before the first.</summary>
        public int CurrentEventIndex()
        {
            if (Data == null) return -1;
            int now = Mathf.FloorToInt(CurrentTime);
            if (_eventCursor >= 0 && _eventCursor < Data.Events.Count && Data.Events[_eventCursor].T == now) return _eventCursor;
            return LastEventIndexAtOrBefore(now);
        }

        private int LastEventIndexAtOrBefore(int t)
        {
            int lo = 0, hi = Data.Events.Count - 1, ans = -1;
            while (lo <= hi)
            {
                int mid = (lo + hi) / 2;
                if (Data.Events[mid].T <= t) { ans = mid; lo = mid + 1; } else hi = mid - 1;
            }
            return ans;
        }

        public List<string> FindDemos() => ReplayLoader.FindReplayFolders(ResolvePath(demoRoot));
    }
}
