package vn.viettechtrans.app.mt.rules

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import vn.viettechtrans.app.mt.Direction

/** The mandatory test table of docs/contracts/mt_app_rule_policy_v1.md §8, on the shipped lexicon. */
class TextRulesTest {
    private val rules = TextRules(RuleLexicon.parse(File("src/main/assets/${RuleLexicon.ASSET}").readText()))
    private val vi = Direction.VI_TO_EN
    private val en = Direction.EN_TO_VI

    private fun decide(text: String, d: Direction) = rules.decide(text, d)

    private fun assertKeep(text: String, note: RuleNote, d: Direction = vi) {
        for (dir in listOf(d, d.reverse)) {
            val r = decide(text, dir)
            assertTrue("$text ($dir): $r", r is InputDecision.Keep && r.note == note)
        }
    }

    @Test
    fun r03LiteralsAreKeptWithoutTheModel() {
        for (t in listOf(
            "JavaScript", "Javascript", "API", "404", "https://example.com/a?b=1", "www.php.net", "dev@example.com", "`npm test`",
            "await fetch('/api/users')", "/api/users", "NullPointerException", "CI/CD", "Docker", "v1.2.3", "3.12", "index.html",
            "C:\\Windows\\System32", "git status", "npm install react", "HTTP 404", "404 Not Found", "API?", "“JavaScript”", "user_id",
            "getUserById", "ENOENT", "MAX_RETRIES", "Python 3.12", "x => x * 2", "SELECT * FROM users", "<div>", "--force",
            "kubectl get pods", "docker ps", "git add .", "os.path", "console.log",
            // Programs that are also ordinary words: with a flag, a file or a verb subcommand.
            "brew install node", "cargo build --release", "su -", "zip -r out.zip src", "ng serve", "yarn add react", "bun run dev",
            "kind create cluster", "rake db:migrate",
            // A URL with a scheme, www. or a path, a drive path or a flag with a value, whose match runs on through a mark
            // glued to its end (emoji, dash), is still kept as typed.
            "https://vnexpress.net/thời-sự\uD83D\uDC4D", "https://vnexpress.net/thời-sự\u2014", "--output=báo-cáo.pdf\uD83D\uDC4D",
            "D:\\Nhạc\\Sơn-Tùng\\Lạc-Trôi.mp3\uD83C\uDFB5", "https://example.com/a.\uD83D\uDC4D\uD83C\uDFFD",
        )) assertKeep(t, RuleNote.KEPT_LITERAL)
    }

    @Test
    fun r03IsNotUsedForSentences() {
        for ((t, d) in listOf(
            "API returns timeout" to en, "Tôi đang học JavaScript" to vi, "Mở file index.html bằng Chrome" to vi, "go home" to en,
            "python developer" to en, "code review" to en, "react" to en, "Settings -> General" to en, "file(s)" to en,
            "Gọi hàm fetch() để lấy dữ liệu" to vi, "TP.HCM" to vi, "và/hoặc" to vi, "input/output" to en, "Select file from list" to en,
            "bun bo hue ngon" to vi, "brew coffee" to en, "snap photos" to en, "poetry book" to en, "download/install/remove" to en,
            "Hello.World" to en, "Settings->General" to en, "su dung app" to vi, "su dung mat khau" to vi, "bun cha" to vi,
            "kind regards" to en, "zip code" to en, "cargo ship" to en, "python version" to en, "java update" to en,
            "make new friends" to en,
            // An emoji or bullet after a space, or glued to a token whose match stops before it, leaves it to the model
            // (chat such as "tien = hanh phuc 💰" is not code because of what it ends with).
            "Cảm ơn \uD83D\uDC4D" to vi, "Thanks \uD83D\uDC4D" to en, "\u2022 Mở file index.html bằng Chrome" to vi,
            "Python 3.12 \uD83D\uDC4D" to en, "\u2022 https://example.com" to en, "tien = hanh phuc \uD83D\uDCB0" to vi,
            "goodMorning \u2600\uFE0F" to en, "goodMorning\u2600\uFE0F" to en, "index.html\uD83D\uDC4D" to en,
            "vnexpress.net\uD83D\uDC4D" to vi, "/api/users\uD83D\uDC4D" to en, "--force\uD83D\uDC4D" to en,
            "192.168.1.1\uD83D\uDC4D" to en,
            // Teen code: ":/" after "k" (không) is an emoticon, not the root of drive K.
            "k:/" to vi,
        )) {
            val r = decide(t, d)
            assertTrue("$t: $r", r !is InputDecision.Keep || r.note != RuleNote.KEPT_LITERAL)
        }
    }

    @Test
    fun r04ContextTermsAreKeptWithAWarning() {
        for (t in listOf("timeout", "production", "database connection pool", "Staging", "merge.", "foreign key constraint")) {
            assertKeep(t, RuleNote.CONTEXT_TERM)
        }
    }

    @Test
    fun r05DialogueWordsAreTranslated() {
        for ((t, d) in listOf("yes" to en, "no" to en, "hello" to en, "Thanks!" to en, "ừ" to vi, "cảm ơn" to vi, "Xin lỗi." to vi)) {
            val r = decide(t, d)
            assertTrue("$t: $r", r is InputDecision.Translate && r.notes.isEmpty())
        }
        val r = decide("laptop", en)
        assertTrue("$r", r is InputDecision.Translate && RuleNote.SHORT_INPUT in r.notes)
        // A long run without spaces is not "rất ngắn".
        val run = decide("a.".repeat(250), en)
        assertTrue("$run", run is InputDecision.Translate && RuleNote.SHORT_INPUT !in run.notes)
    }

    @Test
    fun r06WrongDirectionAsksFirst() {
        val r = decide("Hello, how are you?", vi)
        assertTrue("$r", r is InputDecision.Mismatch && r.suggested == en && r.guess == LangGuess.EN_HIGH)
        val back = decide("Xin chào, bạn khỏe không?", en)
        assertTrue("$back", back is InputDecision.Mismatch && back.suggested == vi)
        // A Vietnamese name or dish inside an English sentence is not Vietnamese text.
        for (t in listOf("I love phở in Hà Nội", "I love phở", "Welcome to Việt Nam!", "Thanks, Dũng!", "Do you like bánh mì?", "phở is delicious")) {
            assertTrue(t, decide(t, en) !is InputDecision.Mismatch)
        }
        // English jargon in a Vietnamese sentence does not make it English.
        assertTrue(decide("Tôi cần fix bug trong production server", en) is InputDecision.Mismatch)
        // A dialogue phrase of the other language is clear evidence.
        assertTrue(decide("thank you", vi) is InputDecision.Mismatch)
        // Mixed Vietnamese with English jargon is fine.
        val mixed = decide("Tôi cần deploy API lên production.", vi)
        assertTrue("$mixed", mixed is InputDecision.Translate && RuleNote.LANGUAGE_OVERRIDDEN !in mixed.notes)
        // "Vẫn dịch": translated, flagged.
        val forced = rules.decide("Hello, how are you?", vi, override = true)
        assertTrue("$forced", forced is InputDecision.Translate && RuleNote.LANGUAGE_OVERRIDDEN in forced.notes)
    }

    @Test
    fun r07UnaccentedVietnameseWarns() {
        for (t in listOf("toi can kiem tra loi API", "chao ban", "cam on ban", "toi muon di ga tau.", "An Do co the chan Proton Mail")) {
            val r = decide(t, vi)
            assertTrue("$t: $r", r is InputDecision.Translate && RuleNote.NO_DIACRITICS in r.notes)
        }
        // The same typed as English is caught by R06.
        assertTrue(decide("cam on ban nhe", en) is InputDecision.Mismatch)
        for (t in listOf("database connection pool", "CPU", "https://example.com", "dev@example.com", "`ls -la`", "API timeout 504", "Hello world")) {
            val d = rules.decide(t, vi, override = true)
            assertTrue("$t: $d", d !is InputDecision.Translate || RuleNote.NO_DIACRITICS !in d.notes)
        }
    }

    @Test
    fun r08SentenceIsTranslatedWholeAndLostTermsAreFlagged() {
        val r = decide("Deploy CI/CD lên staging trước khi merge vào main.", vi)
        assertTrue("$r", r is InputDecision.Translate)
        val ok = rules.checkOutput("Deploy CI/CD lên staging trước khi merge vào main.", "Deploy CI/CD to staging before merging into main.", vi)
        assertEquals(OutputCheck.Valid(emptyList()), ok)
        val lost = rules.checkOutput("Tôi đang học Javascript", "I'm learning Vocabulary", vi)
        assertEquals(OutputCheck.Valid(listOf("JavaScript")), lost)
        val spaced = rules.checkOutput("Tôi dùng CI/CD", "I use CI / CD", vi)
        assertEquals(OutputCheck.Valid(emptyList()), spaced)
        // The policy's own case: an English context word of a Vietnamese sentence that the output loses is flagged.
        assertEquals(
            OutputCheck.Valid(listOf("production")),
            rules.checkOutput("Tôi cần deploy API lên production.", "I need to deploy API to the framework.", vi),
        )
        assertEquals(
            OutputCheck.Valid(listOf("deploy")),
            rules.checkOutput("Deploy CI/CD lên staging trước khi merge vào main.", "Delloy CI/CD to staging ahead of merge in the main.", vi),
        )
        // Inflected forms keep the word; in EN→VI a context word may be translated.
        assertEquals(OutputCheck.Valid(emptyList()), rules.checkOutput("Mình đã commit rồi merge branch", "I committed and then merged the branch", vi))
        assertEquals(OutputCheck.Valid(emptyList()), rules.checkOutput("Deploy to production", "Triển khai lên môi trường sản xuất", en))
        assertEquals(OutputCheck.Valid(emptyList()), rules.checkOutput("Bật WiFi", "Turn on Wi-Fi", vi))
    }

    @Test
    fun r12StructurallyBrokenOutputIsRejected() {
        assertTrue(rules.checkOutput("Xin chào", "  ", vi) is OutputCheck.Invalid)
        val url = rules.checkOutput("Xem https://example.com/docs nhé", "See the docs", vi)
        assertTrue("$url", url is OutputCheck.Invalid && (url as OutputCheck.Invalid).missing.single().kind == LiteralKind.URL)
        val status = rules.checkOutput("API trả về lỗi 504", "The API returns error 503", vi)
        assertTrue("$status", status is OutputCheck.Invalid)
        assertEquals(OutputCheck.Valid(emptyList()), rules.checkOutput("API trả về lỗi 504", "The API returns error 504", vi))
        val email = rules.checkOutput("Gửi về dev@example.com", "Send to dev @ example.com", vi)
        assertTrue("$email", email is OutputCheck.Invalid)
        // Code may only gain or lose spaces ("f()" → "f ()"); a broken name is still lost.
        assertEquals(OutputCheck.Valid(emptyList()), rules.checkOutput("Gọi hàm getData() trước", "Call the getData () function first", vi))
        assertTrue(rules.checkOutput("Gọi hàm getData() trước", "Call the get Date () function first", vi) is OutputCheck.Invalid)
        // Not literals at all: a menu path, a Vietnamese "và/hoặc", a date, a 4-part version.
        for ((src, out) in listOf(
            "Vào Settings->General" to "Go to Cài đặt->Chung",
            "Chọn một và /hoặc hai" to "Choose one and/or two",
            "Ra mắt ngày 25/8/2023" to "Launched on August 25, 2023",
            "Cập nhật OxygenOS 14.0.0.304" to "OxygenOS 14.0.304 update",
        )) assertTrue("$src: ${rules.checkOutput(src, out, vi)}", rules.checkOutput(src, out, vi) is OutputCheck.Valid)
    }

    /**
     * A punctuation mark, symbol or emoji glued to the end of an address, path or flag is not part of it: Student v2
     * cannot write them, so R12 would reject every translation that kept the address. Letters stay part of it.
     */
    @Test
    fun gluedSymbolsAfterAnAddressAreNotPartOfIt() {
        for ((case, out) in listOf(
            ("Read the guide at https://example.com/docs\uD83D\uDC4D before installing." to en) to
                "Bạn đọc hướng dẫn tại https://example.com/docs trước khi cài đặt.",
            ("Xem «https://example.com/a» nhé." to vi) to "See \"https://example.com/a\".",
            ("Tài liệu ở https://example.com/docs… rồi" to vi) to "The docs are at https://example.com/docs...",
            ("Mở www.example.com— trang chính" to vi) to "Open www.example.com, the home page",
            ("Chạy với --name=demo\u2764\uFE0F nhé" to vi) to "Run it with --name=demo",
            ("Mở C:\\Users\\Dat\\notes.txt\uD83D\uDC4D" to vi) to "Open C:\\Users\\Dat\\notes.txt",
        )) {
            val (src, d) = case
            val check = rules.checkOutput(src, out, d)
            assertTrue("$src: $check", check is OutputCheck.Valid)
        }
        val wiki = rules.checkOutput("Xem https://de.wikipedia.org/wiki/Müller nhé", "See https://de.wikipedia.org/wiki/Muller", vi)
        assertTrue("$wiki", wiki is OutputCheck.Invalid && wiki.missing.single().text == "https://de.wikipedia.org/wiki/Müller")
        assertEquals("https://example.com/a", TechLiterals.trimEnd("https://example.com/a.\uD83D\uDC4D\uD83C\uDFFD"))
        assertEquals("https://example.com/(a)", TechLiterals.trimEnd("https://example.com/(a)\u201D"))
        // A code point this Unicode version does not know (a newer emoji on an older phone) or a private one is glued too.
        assertEquals("https://example.com/docs", TechLiterals.trimEnd("https://example.com/docs\u0378"))
        assertEquals("https://example.com/docs", TechLiterals.trimEnd("https://example.com/docs\uE000"))
        // Right after "=" the symbol is the value: kept, so R12 still catches an output that lost it.
        assertEquals("--sep=\u2022", TechLiterals.trimEnd("--sep=\u2022"))
        assertEquals("https://example.com/?sep=\u20AC", TechLiterals.trimEnd("https://example.com/?sep=\u20AC."))
        val sep = rules.checkOutput("Dùng --sep=\u2022 để ngăn cách các cột.", "Use --sep= to separate columns.", vi)
        assertTrue("$sep", sep is OutputCheck.Invalid && sep.missing.single().text == "--sep=\u2022")
        // The value stays whole: after an opening quote (a closing ASCII quote is cut like sentence punctuation), or an
        // emoji of several code points (so R12 can name it).
        assertEquals("--sep='\u2022", TechLiterals.trimEnd("--sep='\u2022'"))
        assertEquals("--sep=\"\u2022", TechLiterals.trimEnd("--sep=\"\u2022\""))
        assertEquals("--sep=\u201C\u2022\u201D", TechLiterals.trimEnd("--sep=\u201C\u2022\u201D."))
        assertEquals("--icon=\u2764\uFE0F", TechLiterals.trimEnd("--icon=\u2764\uFE0F"))
        assertEquals("?flag=\uD83C\uDDFB\uD83C\uDDF3", TechLiterals.trimEnd("?flag=\uD83C\uDDFB\uD83C\uDDF3"))
        assertEquals("--user=\uD83D\uDC68\u200D\uD83D\uDCBB", TechLiterals.trimEnd("--user=\uD83D\uDC68\u200D\uD83D\uDCBB"))
        // A keycap after a digit is drawing around the 2, which the model writes.
        assertEquals("--level=2", TechLiterals.trimEnd("--level=2\uFE0F\u20E3"))
        for ((src, out) in listOf(
            "Dùng --sep='\u2022' để ngăn cách các cột." to "Use --sep='' to separate columns.",
            "Dùng --sep=\"\u2022\" để ngăn cách các cột." to "Use --sep=\"\" to separate columns.",
            "Chạy csvtool --delimiter='\u2502' input.csv" to "Run csvtool --delimiter='' input.csv",
        )) {
            val check = rules.checkOutput(src, out, vi)
            assertTrue("$src: $check", check is OutputCheck.Invalid && check.missing.any { it.text.startsWith("--") && it.text.length > it.text.indexOf('=') + 2 })
        }
    }

    /** A sentence period after an IPv4 address (with or without a port) ends the sentence, not the address. */
    @Test
    fun ipv4BeforeASentencePeriodIsStillAnAddress() {
        for ((src, good, bad) in listOf(
            Triple("IP của máy chủ là 10.0.0.25.", "The server IP is 10.0.0.25.", "The server IP is 10.0.0.2."),
            Triple("Máy chủ ở 192.168.1.10.", "The server is at 192.168.1.10.", "The server is at 192.168.1.1."),
            Triple("Truy cập 192.168.1.1:8080.", "Go to 192.168.1.1:8080.", "Go to 192.168.1.1:8000."),
            Triple("Ping 8.8.8.8.", "Ping 8.8.8.8.", "Ping 8.8.4.4."),
        )) {
            val kept = rules.checkOutput(src, good, vi)
            assertTrue("$src: $kept", kept is OutputCheck.Valid)
            val lost = rules.checkOutput(src, bad, vi)
            assertTrue("$src: $lost", lost is OutputCheck.Invalid && lost.missing.single().kind == LiteralKind.URL)
        }
        // A period before a letter or digit goes on: a 5-part version is no address, not even one that starts like a
        // private address or follows an IP word; a host name is one whole.
        for (t in listOf("Bản 1.2.3.4.5 đã ra.", "Bản 10.0.0.1.5 đã ra.", "IP 192.168.1.1.5")) {
            assertEquals(t, emptyList<Literal>(), rules.literals.spans(t).filter { it.kind == LiteralKind.URL })
        }
        assertEquals(listOf("192.168.1.1.nip.io"), rules.literals.spans("Dùng 192.168.1.1.nip.io nhé.").filter { it.kind == LiteralKind.URL }.map { it.text })
    }

    /** An address, e-mail, path or code must stand whole in the output: one more digit or letter makes another one. */
    @Test
    fun aLiteralMustStandWholeInTheOutput() {
        for ((case, out) in listOf(
            ("Máy chủ ở 192.168.1.10." to vi) to "The server is at 192.168.1.100.",
            ("IP của máy chủ là 10.0.0.2." to vi) to "The server IP is 10.0.0.25.",
            ("Truy cập 192.168.1.1:80." to vi) to "Go to 192.168.1.1:8080.",
            ("Open port 80 on 10.0.0.5:80." to en) to "Mở cổng 80 trên 10.0.0.5:8080.",
            ("Chạy với --port=80." to vi) to "Run with --port=8080.",
            ("Mở c:\\users\\dat\\desktop." to vi) to "Open c:\\users\\dat\\desktop2.",
            ("Gửi về dat@example.com nhé" to vi) to "Send it to mr.dat@example.com",
            ("Xem example.com nhé" to vi) to "See example.com.vn",
            ("Gọi getUserById để lấy user" to vi) to "Call getUserByIds to get the user",
            ("Xem tin tức trên dantri.com.vn nhé." to vi) to "Check the news on dantri.com.",
            // An HTTP status only changes with more digits.
            ("API trả về lỗi 504" to vi) to "The API returns error 5040",
            ("Server trả về HTTP/1.1404 Not Found" to vi) to "The server returned HTTP/1.1 4040 Not Found",
            // A port after which the next sentence was typed on without a space is still the address's.
            ("Mở localhost:3000.Sau đó tải lại" to vi) to "Open localhost:3001. Then reload",
            ("Xem example.com.Sau đó đăng nhập" to vi) to "See example.com.vn. Then log in.",
            ("Truy cập www.lazada.com.my để mua hàng" to vi) to "Visit www.lazada.com to shop",
            // Student v2 q44_b16c's own outputs: the address is gone, broken or another one; the value of a key is translated.
            ("Mình dùng github.com.Con bạn dùng gì?" to vi) to "I used the Gillescan website. What do you use?",
            ("Xem dantri.com.vn:8080.Sau đó đăng nhập" to vi) to "See dantri.com.vn: 8080.Submit the login later.",
            ("Go to example.com.So you can log in" to en) to "Truy cập ví dụ.com để đăng nhập",
            ("Add info.app.name=payment-service to application.properties" to en) to "Thêm info.app.name=dịch vụ thanh toán vào application.properties",
            ("Sign up at example.com.I already have an account" to en) to "Đăng ký tại gmail.com. Tôi đã có tài khoản",
            ("Đặt info.app.Name=MyService trong file cấu hình" to vi) to "Set info.app.Name=Dịch vụ của tôi in the config file",
        )) {
            val (src, d) = case
            val check = rules.checkOutput(src, out, d)
            assertTrue("$src: $check", check is OutputCheck.Invalid && check.reason == "lost_literal")
        }
        // Punctuation, brackets, quotes, a change of case in a host name, or spaces inside code are not more of it; nor is
        // the rest of a host or file name that keeps it whole, nor a letter after an HTTP status.
        for ((case, out) in listOf(
            ("Xem tin tức trên dantri.com.vn nhé." to vi) to "Let's check the news on dantri.com.vn.",
            ("Trang tuyển sinh là tuyensinh.hust.edu.vn." to vi) to "The enrollment website is tuyensinh.hust.edu.vn.",
            ("Sửa lỗi trong docker-compose.dev.yml rồi chạy lại" to vi) to "Fix the error in docker-compose.dev.yml and run it again",
            ("The connection is to localhost.localdomain for testing." to en) to "Kết nối tới localhost.localdomain để thử.",
            ("API trả về lỗi 504" to vi) to "The API returns 504s",
            ("Server trả về HTTP/1.1404 Not Found" to vi) to "The server returned HTTP/1.1404 Not Found",
            ("Server trả về HTTP/1.1404 Not Found" to vi) to "The server returned HTTP/1.1 404 Not Found",
            // The next sentence typed on after an address without a space (Student v2 q44_b16c's own outputs).
            ("Xem example.com.Sau đó đăng nhập" to vi) to "See example.com. Then log in.",
            ("Trang chủ là example.com.Sau khi đăng nhập thì vào mục Cài đặt" to vi) to "The home page is example.com. After logging in, enter the Settings section.",
            ("Visit google.com.Then search for it" to en) to "Truy cập google.com. Sau đó tìm kiếm google.com.",
            ("Mở localhost:3000.Sau đó tải lại" to vi) to "Open localhost:3000. Then reload",
            // A word that keeps the run one code may gain a space before it, not be translated.
            ("Vào example.com.Click vào nút Đăng nhập" to vi) to "Go to example.com. Click the Login button.",
            ("Visit www.example.com.I think it works" to en) to "Truy cập www.example.com. Tôi nghĩ hiệu quả rồi.",
            ("Máy chủ ở 192.168.1.10." to vi) to "The server (192.168.1.10) is down.",
            ("Chạy với --port=80." to vi) to "Run with --port=80, then reload.",
            ("Gửi về dat@example.com nhé" to vi) to "Send it to \"dat@example.com\".",
            ("Xem example.com nhé" to vi) to "See Example.com.",
            ("Run npm install --save-dev before building." to en) to "Chạy npm install --save-dev trước khi build.",
            ("Gọi fetch('/api/users') để lấy dữ liệu" to vi) to "Call fetch ('/api/users') to get the data",
            // Code that only lost the spaces between it and the source's own next or previous word.
            ("Name=External TaskbarName" to vi) to "Name=ExternalTaskbarName",
            ("groups? oi=djqas_ q=\\\\ {@}" to vi) to "groups? oi=djqas_q=\\\\{@}",
            ("Mở [. cpp_BAR_. c] tương ứng" to vi) to "Opens [.cpp_BAR_.c]",
        )) {
            val (src, d) = case
            val check = rules.checkOutput(src, out, d)
            assertTrue("$src: $check", check is OutputCheck.Valid)
        }
    }

    /**
     * An output that keeps the source as typed never loses a literal of it: a host, file, class or package name is never
     * cut short, only before the next sentence typed on without a space; a port stays the address's.
     */
    @Test
    fun anOutputThatKeepsTheSourceKeepsItsLiterals() {
        for (src in listOf(
            "Xem tin tức trên dantri.com.vn nhé.", "Vào fptshop.com.vn/dien-thoai mua đi", "Trang tuyển sinh là tuyensinh.hust.edu.vn.",
            "Báo cáo gửi về moh.gov.vn", "Sửa docker-compose.dev.yml rồi chạy lại", "Mở tsconfig.app.json và đổi target",
            "Nạp socket.io.js trước", "Kết nối tới localhost.localdomain để thử", "Mở a.C:\\Users\\x", "Máy chủ ở 192.168.1.10.",
            "Chạy với --port=80.", "Name=External TaskbarName", "groups? oi=djqas_ q=\\\\ {@}", "Gọi fetch('/api/users') nhé",
            "Server trả về HTTP/1.1404 Not Found", "Xem example.com.Sau đó đăng nhập", "Mở localhost:3000.Sau đó", "Xem example.com:8080.Sau đó",
            "Mở 10.0.0.1:8080.Sau đó", "Lưu trang thành dantri.com.vn.html rồi gửi", "Xem hcm.gov.vn.bak", "Lỗi java.io.FileNotFoundException rồi",
            "Truy cập www.lazada.com.my để mua hàng", "Add info.app.name=payment-service to application.properties",
        )) for (d in listOf(vi, en)) {
            val check = rules.checkOutput(src, src, d)
            assertTrue("$src ($d): $check", check is OutputCheck.Valid)
        }
        fun urls(t: String) = rules.literals.spans(t).filter { it.kind == LiteralKind.URL }.map { it.text }
        assertEquals(listOf("dantri.com.vn"), urls("Xem tin tức trên dantri.com.vn nhé."))
        assertEquals(listOf("chinhphu.gov.vn"), urls("Xem chinhphu.gov.vn"))
        assertEquals(listOf("fptshop.com.vn/dien-thoai"), urls("Vào fptshop.com.vn/dien-thoai mua đi"))
        for (t in listOf("Sửa docker-compose.dev.yml rồi chạy lại", "Mở tsconfig.app.json", "Nạp socket.io.js trước", "Kết nối tới localhost.localdomain")) {
            assertEquals(t, emptyList<String>(), urls(t))
        }
        assertEquals(listOf("example.com", "localhost:8080", "example.com/docs"), urls("Xem example.com. Hoặc localhost:8080. Hay example.com/docs."))
        // The next sentence typed on without a space: an accented word, or a capitalized one that is a frequent Vietnamese
        // or English word, a Vietnamese syllable or a file extension. The port before it stays the address's.
        for ((t, url) in listOf(
            "Xem example.com.Sau đó đăng nhập" to "example.com", "Go to example.com.Then log in" to "example.com",
            "Truy cập example.com.Vui lòng đăng nhập" to "example.com", "Mình dùng github.com.Con bạn dùng gì?" to "github.com",
            "Vào example.com.Đăng nhập trước" to "example.com", "Xem dantri.com.vn.Sau đó đọc tin" to "dantri.com.vn",
            "Vào www.example.com.Sau đó" to "www.example.com",
            "Mở localhost:3000.Sau đó" to "localhost:3000", "Xem example.com:8080.Sau đó" to "example.com:8080",
            "Mở 10.0.0.1:8080.Sau đó" to "10.0.0.1:8080", "Xem dantri.com.vn:8080.Sau đó" to "dantri.com.vn:8080",
            "Go to example.com.So you can log in" to "example.com", "Open example.com.Log in with your Google account" to "example.com",
            // A lowercase country code goes on with the host.
            "Truy cập www.lazada.com.my để mua hàng" to "www.lazada.com.my", "Vào www.india.gov.in/hoi-dap để hỏi" to "www.india.gov.in/hoi-dap",
            // "I" and "A" start English sentences; a word with a Vietnamese letter is prose even before "/".
            "Sign up at example.com.I already have an account" to "example.com", "Visit www.example.com.I think it works" to "www.example.com",
            "Vào example.com.Bật/Tắt chế độ tối" to "example.com", "Vào www.example.com.Bật/Tắt chế độ tối" to "www.example.com",
            // A capitalized ASCII word before "/" goes on as a path.
            "Xem www.example.com.Sau/abc" to "www.example.com.Sau/abc",
        )) assertEquals(t, listOf(url), urls(t))
        // A class, package, key or file name stays one whole, and so does any run with a lowercase word after the host.
        assertKeep("www.lazada.com.my", RuleNote.KEPT_LITERAL)
        assertKeep("info.app.name=MyService", RuleNote.KEPT_LITERAL)
        assertKeep("info.app.Name=MyService", RuleNote.KEPT_LITERAL)
        assertTrue(rules.literals.spans("Add info.app.name=payment-service to application.properties").any { it.kind == LiteralKind.CODE && it.text == "info.app.name=payment-service" })
        for ((t, whole) in listOf(
            "Lỗi java.io.FileNotFoundException rồi" to "CODE:java.io.FileNotFoundException", "Kế thừa android.app.Activity" to "CODE:android.app.Activity",
            "Gói com.example.app.ui" to "CODE:com.example.app.ui", "Xem hcm.gov.vn.bak" to "CODE:hcm.gov.vn.bak",
            "Lưu trang thành dantri.com.vn.html rồi gửi" to "FILE_NAME:dantri.com.vn.html", "Nạp socket.io.js trước" to "FILE_NAME:socket.io.js",
            "Vào google.com.my" to "CODE:google.com.my", "Gói com.example.app.work" to "CODE:com.example.app.work",
            "Xem example.com.sau đó" to "CODE:example.com.sau", "Xem example.com.Sau/abc" to "CODE:example.com.Sau",
            "import com.example.app.R" to "FILE_NAME:com.example.app.R",
        )) assertEquals(t, listOf(whole), rules.literals.spans(t).filter { it.text.contains('.') }.map { "${it.kind}:${it.text}" })
    }

    /** Amounts, teen code and dashed words that only look like an address, a drive path or a flag. */
    @Test
    fun amountsTeenCodeAndDashedWordsAreNotLiterals() {
        for ((case, out) in listOf(
            ("Lương 1.000.000.000/tháng" to vi) to "Salary 1,000,000,000/month",
            ("Giá 1.200.000.000/căn nhé" to vi) to "The price is 1.2 billion per unit",
            ("Thôi k:/" to vi) to "Never mind :/",
            ("Hôm nay --hết-- rồi" to vi) to "That's all for today",
            ("Anh ấy --anh trai tôi-- đã về" to vi) to "He --my brother-- has come back",
            ("Truyện tới đây là --het--" to vi) to "The story ends here --The End--",
            ("He --as I said-- was late." to en) to "Anh ấy --như tôi đã nói-- đến muộn.",
        )) {
            val (src, d) = case
            val check = rules.checkOutput(src, out, d)
            assertTrue("$src: $check", check is OutputCheck.Valid)
        }
        // A dash pair around prose is no flag; a flag before another flag, or alone, still is.
        for (t in listOf("Hôm nay --hết-- rồi", "Hôm nay --vui quá--", "Kết quả --hay hơn-- như mong đợi.", "--het--")) {
            assertEquals(t, emptyList<Literal>(), rules.literals.spans(t).filter { it.kind == LiteralKind.CODE })
        }
        assertEquals(listOf("--amend", "--no-edit"), rules.literals.spans("Chạy git commit --amend --no-edit").filter { it.kind == LiteralKind.CODE }.map { it.text })
        assertEquals(listOf("--force-with-lease"), rules.literals.spans("Dùng --force-with-lease khi push").filter { it.kind == LiteralKind.CODE }.map { it.text })
        // A menu arrow glued to a word ("Settings-->") closes no dash pair.
        assertEquals(listOf("--force"), rules.literals.spans("Dùng --force rồi vào Settings-->General").filter { it.kind == LiteralKind.CODE }.map { it.text })
        assertEquals(listOf("--prod"), rules.literals.spans("build --prod, sau đó dev-->staging-->prod").filter { it.kind == LiteralKind.CODE }.map { it.text })
        assertKeep("--force", RuleNote.KEPT_LITERAL)
        // An uppercase drive, or a lowercase one with a name after it (maybe after . $ % ( [), is still a path.
        for ((t, path) in listOf(
            "Lưu vào D:/" to "D:/", "Mở c:/Users/Dat" to "c:/Users/Dat", "Mở C:\\" to "C:\\", "Mở c:\\Windows\\Temp" to "c:\\Windows\\Temp",
            "Mở c:\\.vscode\\settings.json rồi sửa" to "c:\\.vscode\\settings.json", "Xóa c:\\\$Recycle.Bin đi" to "c:\\\$Recycle.Bin",
            "Sửa c:/.config/app.json" to "c:/.config/app.json", "Vào c:\\..\\windows\\system32" to "c:\\..\\windows\\system32",
            "Mở c:/%APPDATA%/x" to "c:/%APPDATA%/x", "Xem d:\\[Phim]\\a.mkv" to "d:\\[Phim]\\a.mkv", "Giải nén d:\\(Backup)\\a.zip" to "d:\\(Backup)\\a.zip",
        )) {
            assertEquals(t, listOf(path), rules.literals.spans(t).filter { it.kind == LiteralKind.PATH }.map { it.text })
        }
        for (t in listOf("Thôi k:/", "Thôi k:/.", "Thôi k:/)", "k:/...")) {
            assertEquals(t, emptyList<Literal>(), rules.literals.spans(t).filter { it.kind == LiteralKind.PATH })
        }
    }

    /** R08 addition: a superscript the model reads as a plain digit changes a number only after a digit or ")". */
    @Test
    fun superscriptsAfterANumberAreFlagged() {
        assertEquals(listOf("³", "²"), TextRules.rewrittenNumbers("IPv4 có 2³² địa chỉ.", listOf("³", "²")))
        assertEquals(listOf("⁹", "ⁿ", "²"), TextRules.rewrittenNumbers("1 GB = 10⁹ byte, 2ⁿ phần tử, (n+1)² bước", listOf("⁹", "ⁿ", "²")))
        assertEquals(listOf("₂"), TextRules.rewrittenNumbers("Số 1010₂ ở hệ nhị phân", listOf("₂")))
        assertEquals(listOf("₂"), TextRules.rewrittenNumbers("Số (1010)₂ ở hệ nhị phân", listOf("₂")))
        // Superscript letters outside the Superscripts block too: "2ˣ" is read as "2x", "2ᵏ" as "2k".
        assertEquals(listOf("ˣ", "ᵏ"), TextRules.rewrittenNumbers("Giải 2ˣ = 8 và O(2ᵏ).", listOf("ˣ", "ᵏ")))
        // After a letter: a unit or a formula, read as "m2", "CO2", "C6H12O6"; other rewritten characters never count.
        assertEquals(emptyList<String>(), TextRules.rewrittenNumbers("Căn hộ 50m², khí CO₂, đường C₆H₁₂O₆, x² + y²", listOf("²", "₂", "₆", "₁")))
        // Nor after a ")" with no digit before it (a formula, or "(a+b)²" like "x²"), nor an English ordinal ending.
        assertEquals(emptyList<String>(), TextRules.rewrittenNumbers("Dung dịch Ca(OH)₂, phân (NH₄)₂SO₄ và Al₂(SO₄)₃", listOf("₂", "₄", "₃")))
        assertEquals(emptyList<String>(), TextRules.rewrittenNumbers("Tính (a+b)²", listOf("²")))
        assertEquals(emptyList<String>(), TextRules.rewrittenNumbers("Hạng 1ˢᵗ, 2ⁿᵈ, 3ʳᵈ, 4ᵗʰ", listOf("ˢ", "ᵗ", "ⁿ", "ᵈ", "ʳ", "ʰ")))
        assertEquals(emptyList<String>(), TextRules.rewrittenNumbers("Gọi fetch(…) với 2…3 lần", listOf("…")))
        // One occurrence after a digit is enough; the note list joins both R08 sources once each.
        assertEquals(listOf("²"), TextRules.rewrittenNumbers("x² và 2²", listOf("²")))
        assertEquals(listOf("€", "²"), TextRules.symbolsToNote("10€ cho 2² gói, 3² nữa", listOf("€", "\u2014"), listOf("²")))
    }

    /** An x=y or a=>b token with an emoji glued to it is chat, as before the emoji was left out of literals. */
    @Test
    fun chatWithAGluedEmojiIsNotCode() {
        for ((case, out) in listOf(
            ("Gia=150k\uD83D\uDE0D re qua" to vi) to "Price=150k, so cheap",
            ("Freeship=0d\uD83D\uDE0D nha shop" to vi) to "Free shipping, shop",
            ("Làm 8h=>17h\uD83D\uDCBC mệt quá" to vi) to "Working from 8am to 5pm is tiring",
            ("Friday=party\uD83C\uDF89 see you tonight" to en) to "Thứ Sáu là tiệc, hẹn gặp tối nay",
        )) {
            val (src, d) = case
            assertEquals(src, emptyList<Literal>(), rules.literals.spans(src).filter { it.kind == LiteralKind.CODE })
            val check = rules.checkOutput(src, out, d)
            assertTrue("$src: $check", check is OutputCheck.Valid)
        }
    }

    /** Chat-like inputs found by the review: none of them is a technical literal or a wrong-language case. */
    @Test
    fun chatInputsAreNotLiterals() {
        val valid = OutputCheck.Valid(emptyList())
        // Emoticons, arrows between Vietnamese words, a Vietnamese gloss in brackets, a missing space after a period.
        assertEquals(valid, rules.checkOutput("Ok nha=))", "Ok =))", vi))
        assertEquals(valid, rules.checkOutput("Bước 1=>Bước 2 nhé", "Step 1=>Step 2", vi))
        assertEquals(valid, rules.checkOutput("Máy cần thêm RAM(bộ nhớ) mới chạy được", "The machine needs more RAM (memory) to run", vi))
        assertEquals(valid, rules.checkOutput("Xong roi.co the nghi", "Done, can rest", vi))
        // A host name may change case.
        assertEquals(valid, rules.checkOutput("Vào Google.com tìm thử", "Go to google.com and search", vi))
        for (t in listOf("haha =))", "npm install failed again", "docker build works now")) {
            val d = decide(t, en)
            assertTrue("$t: $d", d !is InputDecision.Keep || d.note != RuleNote.KEPT_LITERAL)
        }
        // Short unaccented Vietnamese made of English homographs is not English.
        for (t in listOf("to di day", "on roi", "no di dau roi")) assertTrue(t, decide(t, vi) !is InputDecision.Mismatch)
        // R07 with English jargon around.
        val jargon = decide("deploy len production bi loi timeout", vi)
        assertTrue("$jargon", jargon is InputDecision.Translate && RuleNote.NO_DIACRITICS in jargon.notes)
        // R08 also at the start of an English sentence; "log" is not kept by "login".
        assertEquals(OutputCheck.Valid(listOf("React")), rules.checkOutput("React is a JavaScript library", "Phản ứng là một thư viện JavaScript", en))
        assertEquals(OutputCheck.Valid(listOf("log")), rules.checkOutput("Kiểm tra log giúp mình", "Check the login for me", vi))
        assertEquals(valid, rules.checkOutput("Kiểm tra log giúp mình", "Check the logs for me", vi))
    }

    /** The fixed case set of §8 (assets/text/mt_rule_cases_v1.json, also run by the APK and tools/mt/run_rule_tiers.py). */
    @Test
    fun fixedCaseSetDecisions() {
        val root = kotlinx.serialization.json.Json.parseToJsonElement(File("src/main/assets/${RuleCases.ASSET}").readText())
        val cases = RuleCases.parse(root)
        assertTrue(cases.size >= 39)
        for (c in cases) {
            val d = rules.decide(c.input, c.direction)
            val kind = when (d) {
                is InputDecision.Keep -> "keep"
                is InputDecision.Translate -> "translate"
                is InputDecision.Mismatch -> "mismatch"
                is InputDecision.TooLong -> "too_long"
                is InputDecision.Empty -> "empty"
            }
            assertEquals("${c.id}: $d", c.expect, kind)
            if (d is InputDecision.Keep) assertEquals(c.id, c.rule, d.note.rule)
            if (d is InputDecision.Translate) {
                assertTrue("${c.id}: $d", d.notes.map { it.name }.containsAll(c.notes))
                assertTrue("${c.id}: $d", d.notes.none { it.name in c.noNotes })
            }
        }
    }

    @Test
    fun r02LengthIsCountedInDisplayedCharacters() {
        assertTrue(decide("   \n ", vi) is InputDecision.Empty)
        val five = "a".repeat(495) + " 😀ế🇻🇳" // 499 displayed characters (one space)
        assertEquals(499, TextRules.typedLength(five))
        assertTrue(decide("a".repeat(500), vi) !is InputDecision.TooLong)
        val r = decide("a".repeat(501), vi)
        assertTrue("$r", r is InputDecision.TooLong && r.length == 501)
        // R01 collapses spaces before counting.
        assertEquals(3, TextRules.typedLength("  a  \n b "))
    }

    /**
     * R08 addition: of the characters the model cannot read, only those whose loss changes the meaning are flagged
     * (currency, math, unit marks, letters, digits); dashes, quotes, bullets, emoji and the like are not.
     */
    @Test
    fun unreadableSymbolsKeepOnlyTheOnesThatCarryMeaning() {
        val unreadable = listOf("₫", "€", "₹", "×", "≥", "→", "±", "°", "℃", "″", "‰", "µ", "ü", "ç", "α", "½", "e\u0302\u0301\u0323", "—", "‘", "«", "•", "·", "©", "®", "👍", "🇻🇳", "✓", "\u00A0",
            // Emoji that are also math signs: ◾ ◽ draw as emoji, ↔️ ◻️ ⤴️ ask for it; ↔ as text is a sign.
            "\u25FE", "\u25FD", "\u2194\uFE0F", "\u25FB\uFE0F", "\u2934\uFE0F", "\u2194")
        assertEquals(
            listOf("₫", "€", "₹", "×", "≥", "→", "±", "°", "℃", "″", "‰", "µ", "ü", "ç", "α", "½", "e\u0302\u0301\u0323", "\u2194"),
            TextRules.unreadableSymbols(unreadable),
        )
        assertEquals(emptyList<String>(), TextRules.unreadableSymbols(emptyList()))
    }
}
