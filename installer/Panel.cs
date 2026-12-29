using System;
using System.IO;
using System.Reflection;
using System.Text;

// PartyPatch validates both the vanilla package and the complete 1.0.9 base
// before this step. Replace the mod's own spans only. Keep the chapter
// constants, callback and both navigation paths byte-for-byte.
internal static class Panel {
    const int Layout = 87204, Chapter = 89677, Action = 92536;
    const int Pool = Action + 6, AddedStrings = 95706, ChapterCode = 98295;
    const int PanelCode = 105507, EndCode = 125074, EndChapter = 125080;
    const int Badge = 135135, EndBadge = 135192;

    static void Check(bool ok) {
        if (!ok) throw new InvalidDataException("Unexpected Co-op panel layout.");
    }

    static byte[] Section(BinaryReader input, int length) {
        Check(length > 0 && length <= 65535);
        byte[] data = input.ReadBytes(length);
        Check(data.Length == length);
        return data;
    }

    internal static byte[] Compose(byte[] movie) {
        using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("panel.bin"))
        using (var input = new BinaryReader(stream)) {
            Check(input.ReadUInt32() == 0x31504346); // FCP1
            int count = input.ReadInt32();
            int layoutSize = input.ReadInt32(), stringsSize = input.ReadInt32();
            int codeSize = input.ReadInt32(), badgeSize = input.ReadInt32();
            byte[] layout = Section(input, layoutSize), strings = Section(input, stringsSize);
            byte[] code = Section(input, codeSize), badge = Section(input, badgeSize);
            Check(stream.Position == stream.Length && count > 231 && count <= 65535);
            Check(Encoding.UTF8.GetString(strings).StartsWith("fcRoster\0selectChapter\0", StringComparison.Ordinal));
            int entries = 230;
            foreach (byte value in strings) if (value == 0) ++entries;
            Check(entries == count && strings[strings.Length - 1] == 0);
            Check(movie.Length == 414009 && BitConverter.ToInt32(movie, 4) == movie.Length);
            Check(BitConverter.ToUInt16(movie, Chapter) == (39 * 64 + 63) &&
                  BitConverter.ToInt32(movie, Chapter+2) == EndChapter - Chapter - 6);
            Check(BitConverter.ToUInt16(movie, Action) == (12 * 64 + 63) &&
                  BitConverter.ToInt32(movie, Action+2) == EndCode + 2 - Pool);
            Check(movie[Pool] == 136 && BitConverter.ToUInt16(movie, Pool+1) == ChapterCode - Pool - 3 &&
                  BitConverter.ToUInt16(movie, Pool+3) == 429);
            Check(BitConverter.ToUInt16(movie, Badge) == (37 * 64 + 63) &&
                  BitConverter.ToInt32(movie, Badge+2) == EndBadge - Badge - 6);

            int retained = AddedStrings - (Pool + 5);
            int poolSize = 2 + retained + strings.Length;
            int actionSize = 3 + poolSize + (PanelCode - ChapterCode) + code.Length + 2;
            int chapterSize = Action - (Chapter + 6) + 6 + actionSize + 4;
            Check(poolSize <= 65535);
            using (var result = new MemoryStream())
            using (var output = new BinaryWriter(result)) {
                output.Write(movie, 0, Layout);
                output.Write(layout);
                output.Write(movie, Chapter, 2);
                output.Write(chapterSize);
                output.Write(movie, Chapter+6, Action-(Chapter+6)+2);
                output.Write(actionSize);
                output.Write((byte)136);
                output.Write((ushort)poolSize);
                output.Write((ushort)count);
                output.Write(movie, Pool+5, retained);
                output.Write(strings);
                output.Write(movie, ChapterCode, PanelCode-ChapterCode);
                output.Write(code);
                output.Write(movie, EndCode, Badge-EndCode);
                output.Write(badge);
                output.Write(movie, EndBadge, movie.Length-EndBadge);
                result.Position = 4;
                output.Write(checked((int)result.Length));
                return result.ToArray();
            }
        }
    }
}
