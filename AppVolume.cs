using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;

namespace MusicCapsule
{
    // One app's volume in the Windows volume mixer (separate from the main
    // volume and from the app's own slider). Uses Core Audio directly.
    internal static class AppVolume
    {
        // 0-1, or -1 if the app has no audio session right now.
        public static float Get(string processName, out bool muted)
        {
            float result = -1;
            bool anyMuted = false;
            ForEach(processName, v =>
            {
                float level;
                if (v.GetMasterVolume(out level) == 0 && level > result) result = level;
                bool m;
                if (v.GetMute(out m) == 0 && m) anyMuted = true;
            });
            muted = anyMuted;
            return result;
        }

        public static void Set(string processName, float level)
        {
            if (level < 0) level = 0;
            if (level > 1) level = 1;
            Guid context = Guid.Empty;
            ForEach(processName, v =>
            {
                v.SetMasterVolume(level, ref context);
                if (level > 0) v.SetMute(false, ref context);
            });
        }

        public static void SetMute(string processName, bool mute)
        {
            Guid context = Guid.Empty;
            ForEach(processName, v => v.SetMute(mute, ref context));
        }

        private static void ForEach(string processName, Action<ISimpleAudioVolume> action)
        {
            if (string.IsNullOrEmpty(processName)) return;
            var pids = new HashSet<uint>();
            try
            {
                foreach (var p in Process.GetProcessesByName(processName))
                {
                    pids.Add((uint)p.Id);
                    p.Dispose();
                }
            }
            catch (Exception)
            {
                return;
            }
            if (pids.Count == 0) return;

            IMMDeviceEnumerator enumerator = null;
            IMMDeviceCollection devices = null;
            try
            {
                enumerator = (IMMDeviceEnumerator)new MMDeviceEnumeratorComObject();
                if (enumerator.EnumAudioEndpoints(0 /* render */, 1 /* active */, out devices) != 0 || devices == null) return;
                int deviceCount;
                devices.GetCount(out deviceCount);
                for (int d = 0; d < deviceCount; d++)
                {
                    IMMDevice device = null;
                    object managerObj = null;
                    IAudioSessionEnumerator sessions = null;
                    try
                    {
                        if (devices.Item(d, out device) != 0 || device == null) continue;
                        Guid iid = typeof(IAudioSessionManager2).GUID;
                        if (device.Activate(ref iid, 0x17 /* CLSCTX_ALL */, IntPtr.Zero, out managerObj) != 0 || managerObj == null) continue;
                        var manager = (IAudioSessionManager2)managerObj;
                        if (manager.GetSessionEnumerator(out sessions) != 0 || sessions == null) continue;
                        int count;
                        sessions.GetCount(out count);
                        for (int i = 0; i < count; i++)
                        {
                            IAudioSessionControl2 control = null;
                            try
                            {
                                if (sessions.GetSession(i, out control) != 0 || control == null) continue;
                                uint pid;
                                if (control.GetProcessId(out pid) < 0 || !pids.Contains(pid)) continue;
                                var volume = control as ISimpleAudioVolume;
                                if (volume != null) action(volume);
                            }
                            finally
                            {
                                Release(control);
                            }
                        }
                    }
                    finally
                    {
                        Release(sessions);
                        Release(managerObj);
                        Release(device);
                    }
                }
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
            finally
            {
                Release(devices);
                Release(enumerator);
            }
        }

        private static void Release(object o)
        {
            if (o != null && Marshal.IsComObject(o)) Marshal.ReleaseComObject(o);
        }

        // ---- Core Audio COM interfaces (only the methods used are typed;
        // the rest are placeholders that keep the vtable order right) --------

        [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
        private class MMDeviceEnumeratorComObject
        {
        }

        [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDeviceEnumerator
        {
            [PreserveSig] int EnumAudioEndpoints(int dataFlow, int stateMask, out IMMDeviceCollection devices);
        }

        [ComImport, Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDeviceCollection
        {
            [PreserveSig] int GetCount(out int count);
            [PreserveSig] int Item(int index, out IMMDevice device);
        }

        [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IMMDevice
        {
            [PreserveSig] int Activate(ref Guid iid, int clsCtx, IntPtr activationParams, [MarshalAs(UnmanagedType.IUnknown)] out object iface);
        }

        [ComImport, Guid("77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioSessionManager2
        {
            [PreserveSig] int GetAudioSessionControl(IntPtr sessionGuid, int flags, out IntPtr control);
            [PreserveSig] int GetSimpleAudioVolume(IntPtr sessionGuid, int flags, out IntPtr volume);
            [PreserveSig] int GetSessionEnumerator(out IAudioSessionEnumerator sessions);
        }

        [ComImport, Guid("E2F5BB11-0570-40CA-ACDD-3AA01277DEE8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioSessionEnumerator
        {
            [PreserveSig] int GetCount(out int count);
            [PreserveSig] int GetSession(int index, out IAudioSessionControl2 session);
        }

        [ComImport, Guid("BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface IAudioSessionControl2
        {
            // IAudioSessionControl
            [PreserveSig] int GetState(out int state);
            [PreserveSig] int GetDisplayName(out IntPtr name);
            [PreserveSig] int SetDisplayName(IntPtr name, IntPtr context);
            [PreserveSig] int GetIconPath(out IntPtr path);
            [PreserveSig] int SetIconPath(IntPtr path, IntPtr context);
            [PreserveSig] int GetGroupingParam(out Guid param);
            [PreserveSig] int SetGroupingParam(IntPtr param, IntPtr context);
            [PreserveSig] int RegisterAudioSessionNotification(IntPtr client);
            [PreserveSig] int UnregisterAudioSessionNotification(IntPtr client);
            // IAudioSessionControl2
            [PreserveSig] int GetSessionIdentifier(out IntPtr id);
            [PreserveSig] int GetSessionInstanceIdentifier(out IntPtr id);
            [PreserveSig] int GetProcessId(out uint pid);
        }

        [ComImport, Guid("87CE5498-68D6-44E5-9215-6DA47EF883D8"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        private interface ISimpleAudioVolume
        {
            [PreserveSig] int SetMasterVolume(float level, ref Guid eventContext);
            [PreserveSig] int GetMasterVolume(out float level);
            [PreserveSig] int SetMute([MarshalAs(UnmanagedType.Bool)] bool mute, ref Guid eventContext);
            [PreserveSig] int GetMute([MarshalAs(UnmanagedType.Bool)] out bool mute);
        }
    }
}
