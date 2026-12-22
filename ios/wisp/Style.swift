import SwiftUI

/// Wisp's colours: black on white, on the warm off-white ground of rab and stash.
enum Wisp {
    static let background = Color(red: 0.96, green: 0.96, blue: 0.94)
}

/// The app's compact measure, the same as rab's and stash's: one size of type,
/// one height of row, and the margins.
enum Compact {
    static let font = Font.subheadline
    /// What is said more quietly: a hint, a reason.
    static let small = Font.footnote
    /// A field, a button, a row: all this tall.
    static let row: CGFloat = 32
    /// From the edge of the screen to a box.
    static let margin: CGFloat = 12
    /// From the edge of a box to what is written in it.
    static let inset: CGFloat = 12
    static let corner: CGFloat = 10
    /// Between two boxes.
    static let gap: CGFloat = 8
}

extension View {
    /// Wisp's look on a whole screen: black type on white, in the system's own
    /// face at the one size.
    func wispLook() -> some View {
        font(Compact.font)
            .tint(.black)
            .preferredColorScheme(.light)
            .scrollIndicators(.hidden, axes: .vertical)
    }

    /// A field or a button's label as one compact row.
    func compactRow() -> some View {
        padding(.horizontal, Compact.inset)
            .frame(maxWidth: .infinity, minHeight: Compact.row, alignment: .leading)
            .contentShape(Rectangle())
    }

    /// A white box on the ground, for rows.
    func whiteBox() -> some View {
        background(Color.white, in: RoundedRectangle(cornerRadius: Compact.corner))
    }
}

/// The black button a screen ends in: white on black once it can be pressed,
/// grey until then.
struct BlackButton: View {
    let title: LocalizedStringKey
    var ready = true
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Text(title)
                .foregroundStyle(.white)
                .compactRow()
                .background(ready ? Color.black : Color(white: 0.78), in: RoundedRectangle(cornerRadius: Compact.corner))
        }
        .buttonStyle(.plain)
        // Not `disabled`, which would fade the grey and its word further.
        .allowsHitTesting(ready)
    }
}

/// The top of the screen: "wisp" at the left, in Gill Sans Bold.
struct WispHeader: View {
    @ScaledMetric private var titleSize = 24

    var body: some View {
        HStack {
            Text(verbatim: "wisp")
                .font(.custom("GillSans-Bold", fixedSize: titleSize))
                .fixedSize()
                .accessibilityAddTraits(.isHeader)
            Spacer()
        }
        .padding(.horizontal, 12)
        .padding(.vertical, 6)
        .background(Wisp.background)
    }
}
