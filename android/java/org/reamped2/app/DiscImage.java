package org.reamped2.app;

import java.io.Closeable;
import java.io.EOFException;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/**
 * Reads the files of an original Xbox disc image (XDVDFS), full dumps and
 * trimmed .xiso files alike, and checks that it is the retail Amped 2, as the
 * PC installer does (installer/src/DiscImage.cs).
 */
final class DiscImage implements Closeable {
    static final class Entry {
        final String path;          // "Audio/Music.xwb"
        final long offset, size;    // in the image, in bytes

        Entry(String path, long offset, long size) {
            this.path = path;
            this.offset = offset;
            this.size = size;
        }
    }

    private static final int SECTOR = 2048;
    private static final byte[] MAGIC = "MICROSOFT*XBOX*MEDIA".getBytes(StandardCharsets.US_ASCII);
    /* Where the game's part starts: a trimmed image, then full dumps. */
    private static final long[] PARTITIONS = { 0, 0x18300000L, 0x0FD90000L, 0x02080000L };
    private static final int MAX_FILES = 100000;

    private static final int AMPED2 = 0x4D530041;       // "MS-065", both releases
    /* The USA and European discs share one program; pre-release and dev-kit
     * builds have the same title ID and another entry point. */
    private static final int RETAIL_ENTRY = 0x00254899, ENTRY_KEY = 0xA8FC57AB;

    private final FileChannel in;
    private final long partition;
    final List<Entry> files = new ArrayList<>();
    /** The volume's own description: tells one disc's files from another's. */
    final byte[] id;
    long bytes;

    DiscImage(FileChannel in) throws IOException {
        this.in = in;
        long at = -1;
        ByteBuffer head = null;
        for (long p : PARTITIONS) {
            if (in.size() < p + 33L * SECTOR)
                continue;
            head = read(p + 32L * SECTOR, SECTOR);
            if (magic(head, 0) && magic(head, 0x7EC)) {
                at = p;
                break;
            }
        }
        if (at < 0)
            throw new PackImporter.PackException("This is not an Xbox disc image. Choose the .iso of your Amped 2 "
                    + "disc (unzipped, if it came in a .zip or .7z).");
        partition = at;
        id = head.array();
        folder(head.getInt(0x14), head.getInt(0x18), "", new HashSet<Long>());
        check();
    }

    private static boolean magic(ByteBuffer b, int at) {
        for (int i = 0; i < MAGIC.length; i++)
            if (b.get(at + i) != MAGIC[i])
                return false;
        return true;
    }

    private static IOException damaged() {
        return new PackImporter.PackException("The disc image is damaged or not complete. Copy it to this device "
                + "again, or make a new one from your disc.");
    }

    private ByteBuffer read(long at, int n) throws IOException {
        ByteBuffer b = ByteBuffer.allocate(n).order(ByteOrder.LITTLE_ENDIAN);
        while (b.hasRemaining())
            if (in.read(b, at + b.position()) <= 0)
                throw new EOFException("the image ends at " + in.size());
        b.flip();
        return b;
    }

    /** One folder's table: a binary tree of entries, offsets in 4 bytes. */
    private void folder(int sector, int size, String path, Set<Long> seen) throws IOException {
        long at = partition + (sector & 0xFFFFFFFFL) * SECTOR;
        if (size == 0)
            return;
        if (size < 0 || size > 16 << 20 || at + size > in.size() || !seen.add(at))
            throw damaged();
        ByteBuffer t = read(at, size);
        List<Integer> todo = new ArrayList<>();
        Set<Integer> done = new HashSet<>();
        todo.add(0);
        while (!todo.isEmpty()) {
            int e = todo.remove(todo.size() - 1);
            if (!done.add(e))
                continue;
            if (e + 14 > size)
                throw damaged();
            int left = t.getShort(e) & 0xFFFF, right = t.getShort(e + 2) & 0xFFFF;
            if (left == 0xFFFF)             // padding: an empty folder
                continue;
            int start = t.getInt(e + 4), length = t.getInt(e + 8);
            int flags = t.get(e + 12) & 0xFF, n = t.get(e + 13) & 0xFF;
            if (n == 0 || e + 14 + n > size)
                throw damaged();
            String name = new String(t.array(), e + 14, n, StandardCharsets.ISO_8859_1);
            if (name.equals(".") || name.equals("..") || name.indexOf('/') >= 0
                    || name.indexOf('\\') >= 0 || name.indexOf('\0') >= 0)
                throw damaged();
            if ((flags & 0x10) != 0) {
                folder(start, length, path + name + "/", seen);
            } else {
                long offset = partition + (start & 0xFFFFFFFFL) * SECTOR, bytesIn = length & 0xFFFFFFFFL;
                if (offset + bytesIn > in.size() || files.size() >= MAX_FILES)
                    throw damaged();
                files.add(new Entry(path + name, offset, bytesIn));
                bytes += bytesIn;
            }
            if (left != 0)
                todo.add(left * 4);
            if (right != 0)
                todo.add(right * 4);
        }
    }

    Entry find(String path) {
        for (Entry e : files)
            if (e.path.equalsIgnoreCase(path))
                return e;
        return null;
    }

    /** Title and build, from the program's header (XBE) and certificate. */
    private void check() throws IOException {
        Entry xbe = find("default.xbe");
        if (xbe == null || xbe.size < 0x400)
            throw new PackImporter.PackException("This disc image has no game on it (no default.xbe).");
        ByteBuffer h = read(xbe.offset, (int) Math.min(xbe.size, 0x4000));
        if (h.getInt(0) != 0x48454258)      // "XBEH"
            throw damaged();
        long cert = (h.getInt(0x118) & 0xFFFFFFFFL) - (h.getInt(0x104) & 0xFFFFFFFFL);
        if (cert < 0 || cert + 0xA4 > h.limit())
            throw damaged();
        if (h.getInt((int) cert + 8) != AMPED2) {
            String title = new String(h.array(), (int) cert + 0x0C, 80, StandardCharsets.UTF_16LE);
            int end = title.indexOf('\0');
            title = (end < 0 ? title : title.substring(0, end)).trim();
            throw new PackImporter.PackException("This is a disc image of "
                    + (title.isEmpty() ? "another game" : "\u201C" + title + "\u201D")
                    + ", not Amped 2.");
        }
        if ((h.getInt(0x128) ^ ENTRY_KEY) != RETAIL_ENTRY)
            throw new PackImporter.PackException("This is another build of Amped 2, such as a pre-release disc. "
                    + "RE-Amped2 works with the retail game, USA or Europe.");
    }

    /** Up to b's capacity from a file on the disc; the number of bytes read. */
    int read(Entry e, long at, ByteBuffer b) throws IOException {
        b.clear();
        b.limit((int) Math.min(b.capacity(), e.size - at));
        while (b.hasRemaining())
            if (in.read(b, e.offset + at + b.position()) <= 0)
                throw damaged();
        b.flip();
        return b.limit();
    }

    @Override
    public void close() throws IOException {
        in.close();
    }
}
