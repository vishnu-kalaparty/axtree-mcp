import AppKit

public enum Pasteboard {
    /// `text` sits on the clipboard marked transient and concealed (clipboard managers skip it) while `body` runs, then the
    /// saved items come back after 150 ms unless the user copied something meanwhile.
    public static func with<T>(_ text: String, _ body: () -> T) -> T {
        let board = NSPasteboard.general
        let saved = (board.pasteboardItems ?? []).map { item in item.types.compactMap { t in item.data(forType: t).map { (t, $0) } } }
        let mine = NSPasteboardItem()
        mine.setString(text, forType: .string)
        for marker in ["org.nspasteboard.TransientType", "org.nspasteboard.ConcealedType"] { mine.setData(Data(), forType: .init(marker)) }
        board.clearContents()
        board.writeObjects([mine])
        let written = board.changeCount
        defer {
            usleep(150_000)
            if board.changeCount == written {
                board.clearContents()
                board.writeObjects(saved.map { types in
                    let item = NSPasteboardItem()
                    for (type, data) in types { item.setData(data, forType: type) }
                    return item
                })
            }
        }
        return body()
    }
}
