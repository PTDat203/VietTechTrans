package vn.viettechtrans.app.ui.translate

import android.graphics.Bitmap
import android.net.Uri
import android.util.Log
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import java.util.concurrent.atomic.AtomicInteger
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineExceptionHandler
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import vn.viettechtrans.app.AppContainer
import vn.viettechtrans.app.Incoming
import vn.viettechtrans.app.mt.Direction
import vn.viettechtrans.app.mt.Lang
import vn.viettechtrans.app.mt.glossary.GlossaryStatus
import vn.viettechtrans.app.mt.glossary.GlossaryTrace
import vn.viettechtrans.app.mt.glossary.TermLookup
import vn.viettechtrans.app.mt.glossary.TermsFound
import vn.viettechtrans.app.mt.glossary.termsFound
import vn.viettechtrans.app.ui.common.TermNotes
import vn.viettechtrans.app.mt.rules.InputDecision
import vn.viettechtrans.app.mt.rules.LangGuess
import vn.viettechtrans.app.mt.rules.RuleNote
import vn.viettechtrans.app.mt.rules.TextRules
import vn.viettechtrans.app.ocr.ImageOverlay
import vn.viettechtrans.app.ocr.OcrText
import vn.viettechtrans.app.ocr.PlacedBlock
import vn.viettechtrans.app.speech.EngineRole
import vn.viettechtrans.app.speech.ListenConfig
import vn.viettechtrans.app.speech.ListenOutcome
import vn.viettechtrans.app.speech.Listener
import vn.viettechtrans.app.text.SttPostProcessor
import vn.viettechtrans.app.turn.MtOutcome
import vn.viettechtrans.app.turn.TurnTimings

/**
 * Core glossary terms of one translation (DR-12): [notes] mark them in the result card, [terms] lists them under it
 * (null when none matched); [unavailable] says why lookup could not run (the glossary is missing, broken or does not
 * match the manifest). DR-13: [source] is the sentence that was translated and [sourceNotes] mark its terms; the input
 * box cannot have links, so the result card repeats the sentence when it has a marked term.
 */
data class TermView(
    val terms: TermsFound? = null,
    val notes: TermNotes = TermNotes(),
    val unavailable: String? = null,
    val source: String = "",
    val sourceNotes: TermNotes = TermNotes(),
)

/** READING_IMAGE: Dịch ảnh, the text of a picture is being read (DR-10). */
enum class Phase { IDLE, LOADING, LISTENING, RECOGNIZING, READING_IMAGE, TRANSLATING, SPEAKING }

data class TranslateUiState(
    val direction: Direction = Direction.VI_TO_EN,
    /** Load time of each model already in RAM (ms), shown under the mic. */
    val loadedMs: Map<EngineRole, Long> = emptyMap(),
    val input: String = "",
    val phase: Phase = Phase.IDLE,
    val partial: String = "",
    val level: Float = 0f,
    val translation: String? = null,
    /** Source text that produced [translation] (or the last transcript when there is no translator). */
    val lastSource: String? = null,
    val timings: TurnTimings? = null,
    /** The result came from the keyboard (R13: "MT … ms" only, read aloud only on request). */
    val typedResult: Boolean = false,
    /** Rules of the text policy that fired on the result (shown on the result card). */
    val notes: List<RuleNote> = emptyList(),
    val checkTerms: List<String> = emptyList(),
    /**
     * Core glossary terms found in [translation] (docs/contracts/mt_package_v3.md §7, DR-12): marked in it and listed
     * under it. An R03/R04 kept literal has only its source marked (DR-13); null when there is none. Display only:
     * the translation is never changed by it. The screen shows it only while "Chú thích thuật ngữ IT" is on.
     */
    val termView: TermView? = null,
    /** R02: "Dịch" was tapped with nothing to translate. */
    val emptyTried: Boolean = false,
    /** R06: the text looks like the other language; waiting for "Đổi sang …" or "Vẫn dịch". */
    val mismatch: LangGuess? = null,
    /** The text the R06 question is about (the answer applies to it, even if the box changed meanwhile). */
    val mismatchText: String = "",
    val notice: String? = null,
    /** null while checking. */
    val hasTranslator: Boolean? = null,
    val loading: Set<EngineRole> = emptySet(),
    /** Dịch ảnh: a small copy of the picture whose text is in the box, until the user removes it. */
    val image: Bitmap? = null,
    /** Lines read from [image] and the time it took. */
    val imageLines: Int = 0,
    val imageMs: Long? = null,
    /** Dịch trên ảnh: the picture (at most 2048 px) and the blocks whose text is in the box, one line each. */
    val imagePage: Bitmap? = null,
    val imageBlocks: List<PlacedBlock> = emptyList(),
    /** [imagePage] with [translation] drawn over its blocks. */
    val overlay: Bitmap? = null,
    /** The box no longer has one line per block of the picture, so the translation cannot be drawn on it. */
    val overlayUnmatched: Boolean = false,
    /** A launcher shortcut asked for the picture picker; the screen opens it once and calls [TranslateViewModel.pickImageHandled]. */
    val pickImageRequest: Boolean = false,
) {
    /** Recognizing, reading a picture or translating: the source text must not change. Loading/listening still allow typing. */
    val busy: Boolean get() = phase == Phase.RECOGNIZING || phase == Phase.READING_IMAGE || phase == Phase.TRANSLATING

    /** The box no longer holds the text of a picture. */
    fun withoutImage() = copy(
        image = null, imageLines = 0, imageMs = null, imagePage = null, imageBlocks = emptyList(), overlay = null, overlayUnmatched = false,
    )
}

/** Dịch screen: one person, voice or typing, CUT semantics (a new tap interrupts speech). */
class TranslateViewModel(private val c: AppContainer) : ViewModel() {
    companion object {
        /** Let the first frames render before parsing tens of MB of models. */
        const val PRELOAD_DELAY_MS = 1_500L

        const val NO_TEXT_IN_IMAGE = "Không tìm thấy chữ trong ảnh. Hãy chụp gần, đủ sáng và giữ máy thẳng."

        /** Glossary entries listed under a translation. */
        const val MAX_TERMS = 6

        /** Shown while the model takes longer than [vn.viettechtrans.app.turn.TurnRunner.MT_WATCHDOG_MS]; gone with the call. */
        const val SLOW_MT_NOTICE = "Mô hình dịch chưa phản hồi… Có thể bấm Huỷ."
    }

    private val _state = MutableStateFlow(TranslateUiState())
    val state: StateFlow<TranslateUiState> = _state.asStateFlow()

    private var job: Job? = null
    private var preloadJob: Job? = null

    /** Numbers the glossary lookups of this screen for the query trace ("dich#3", DR-12 §7.6). */
    private val lookups = AtomicInteger()
    private var stopHandle: Listener.StopHandle? = null

    /** Any unexpected error in a screen job becomes a notice instead of closing the app. */
    private val errors = CoroutineExceptionHandler { _, e ->
        _state.update { it.copy(phase = Phase.IDLE, partial = "", notice = "Lỗi: ${e.message ?: e.javaClass.simpleName}") }
    }

    private fun launchSafe(block: suspend CoroutineScope.() -> Unit): Job = viewModelScope.launch(errors, block = block)

    init {
        launchSafe {
            val t = c.translators.active()
            _state.update { it.copy(hasTranslator = t != null) }
        }
        launchSafe { c.speechEngines.loading.collect { l -> _state.update { it.copy(loading = l) } } }
        launchSafe { c.speechEngines.loaded.collect { l -> _state.update { it.copy(loadedMs = l) } } }
        launchSafe { c.speaker.speaking.collect { s -> if (!s) _state.update { if (it.phase == Phase.SPEAKING) it.copy(phase = Phase.IDLE) else it } } }
    }

    /**
     * Text selected or shared in another app, a shared picture, or a launcher shortcut ([Incoming]). The screen runs
     * this only while it is resumed: a launcher shortcut clears the task, and the screen of the activity being
     * replaced (already paused) must not take the item before the new activity shows it.
     */
    suspend fun receiveIncoming() {
        c.incoming.pending.filterNotNull().collect { c.incoming.take()?.let(::handleIncoming) }
    }

    private fun handleIncoming(item: Incoming) {
        when (item) {
            is Incoming.Text -> {
                if (_state.value.busy) return
                stopListeningAndSpeech()
                clearResult()
                _state.update { it.withoutImage().copy(input = item.text, emptyTried = false) }
                translateInput()
            }
            is Incoming.Image -> onImage(item.uri)
            Incoming.PickImage -> _state.update { it.copy(pickImageRequest = true) }
            Incoming.OpenTranslate -> Unit
        }
    }

    fun pickImageHandled() = _state.update { it.copy(pickImageRequest = false) }

    private fun stopListeningAndSpeech() {
        stopHandle?.stop()
        job?.cancel()
        job = null
        c.speaker.stop()
        _state.update { if (it.phase == Phase.LISTENING || it.phase == Phase.LOADING || it.phase == Phase.SPEAKING) it.copy(phase = Phase.IDLE, partial = "") else it }
    }

    private fun clearResult() = _state.update {
        it.copy(
            translation = null, lastSource = null, timings = null, notes = emptyList(), checkTerms = emptyList(), termView = null, mismatch = null,
            notice = null, overlay = null, overlayUnmatched = false,
        )
    }

    /**
     * Dịch ảnh (DR-10): reads the text of the picture into the box, then translates it like typed text
     * (rules R01–R07, not read aloud by itself, R13). A text longer than the R02 limit stays in the box to be trimmed.
     */
    fun onImage(uri: Uri) {
        if (_state.value.busy) return
        stopListeningAndSpeech()
        clearResult()
        _state.update { it.withoutImage().copy(phase = Phase.READING_IMAGE) }
        job = launchSafe {
            _state.update { it.copy(image = c.imageText.preview(uri)) }
            val r = try {
                c.imageText.read(uri)
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                _state.update { it.copy(phase = Phase.IDLE, notice = "Không đọc được ảnh: ${e.message ?: e.javaClass.simpleName}") }
                return@launchSafe
            }
            if (r.text.isBlank()) {
                _state.update { it.copy(phase = Phase.IDLE, imageMs = r.ms, notice = NO_TEXT_IN_IMAGE) }
                return@launchSafe
            }
            val length = TextRules.typedLength(r.text)
            val tooLong = length > TextRules.MAX_CHARS
            _state.update {
                it.copy(
                    phase = Phase.IDLE, input = r.text, emptyTried = false, imageLines = r.lines, imageMs = r.ms,
                    imagePage = r.page, imageBlocks = r.blocks,
                    notice = if (tooLong) "Ảnh có $length ký tự chữ, quá giới hạn ${TextRules.MAX_CHARS}. Xoá bớt phần không cần rồi bấm Dịch." else null,
                )
            }
            // This job is done: translateInput starts its own (and must not cancel this one mid-update).
            job = null
            if (!tooLong) translateInput()
        }
    }

    /** "×" on the picture: the text read from it stays in the box. */
    fun clearImage() = _state.update { it.withoutImage() }

    /** Screen became visible (also when coming back from Hội thoại): keep only this direction's models. */
    fun onShown() = preload(delayMs = PRELOAD_DELAY_MS)

    /** "⇄": reverse the direction; the last translation becomes the new input (like Google Translate, never cut: R02). */
    fun swap() {
        val s = _state.value
        if (s.busy || s.phase == Phase.LISTENING || s.phase == Phase.LOADING) return
        c.speaker.stop()
        _state.update {
            // The box now holds the translation, no longer the text of the picture.
            (if (it.translation != null) it.withoutImage() else it.copy(overlay = null, overlayUnmatched = false)).copy(
                direction = it.direction.reverse,
                input = it.translation ?: it.input,
                translation = null,
                lastSource = null,
                timings = null,
                notes = emptyList(),
                checkTerms = emptyList(),
                termView = null,
                mismatch = null,
                notice = null,
            )
        }
        preload(delayMs = 0)
    }

    /**
     * Keeps only the models of this direction (STT of the source, TTS of the target)
     * and loads them in the background, one at a time, at low priority.
     */
    private fun preload(delayMs: Long) {
        val d = _state.value.direction
        preloadJob?.cancel()
        preloadJob = launchSafe {
            delay(delayMs)
            c.speechEngines.retainOnly(setOf(EngineRole.stt(d.source), EngineRole.tts(d.target)))
            runCatching { c.speechEngines.stt(d.source) }
            runCatching { c.speechEngines.tts(d.target) }
            runCatching { c.translators.retainOnly(setOf(d)) }
            // Parsed once for both directions, so the first translation does not wait for it.
            runCatching { c.glossary() }
        }
    }

    fun setDirection(direction: Direction) {
        val s = _state.value
        if (s.busy || s.phase == Phase.LISTENING || s.phase == Phase.LOADING || direction == s.direction) return
        c.speaker.stop()
        _state.update {
            it.copy(
                direction = direction, translation = null, lastSource = null, timings = null, notes = emptyList(), termView = null, notice = null,
                overlay = null, overlayUnmatched = false,
            )
        }
        preload(delayMs = 0)
    }

    /** R02: the text is kept whatever its length; the counter and the "Dịch" button follow the policy count. */
    fun onInput(text: String) = _state.update { it.copy(input = text, emptyTried = false) }

    fun showNotice(text: String) = _state.update { it.copy(notice = text) }
    fun dismissNotice() = _state.update { it.copy(notice = null) }

    fun micTapped() {
        when (_state.value.phase) {
            Phase.LISTENING, Phase.LOADING -> stopHandle?.stop()
            Phase.RECOGNIZING, Phase.READING_IMAGE, Phase.TRANSLATING -> Unit
            Phase.IDLE, Phase.SPEAKING -> startListening()
        }
    }

    private fun startListening() {
        c.speaker.stop()
        job?.cancel()
        val handle = Listener.StopHandle()
        stopHandle = handle
        val direction = _state.value.direction
        _state.update { it.copy(phase = Phase.LOADING, partial = "", level = 0f, notice = null, mismatch = null) }
        job = launchSafe {
            val outcome = c.listener.listen(
                lang = direction.source,
                cfg = ListenConfig(),
                stop = handle,
                onPartial = { p -> _state.update { it.copy(partial = p) } },
                onLevel = { l ->
                    _state.update { if (it.phase == Phase.LOADING) it.copy(phase = Phase.LISTENING, level = l) else it.copy(level = l) }
                },
            )
            _state.update { it.copy(phase = Phase.RECOGNIZING, level = 0f) }
            when (outcome) {
                is ListenOutcome.Failed -> _state.update { it.copy(phase = Phase.IDLE, partial = "", notice = outcome.message) }
                ListenOutcome.NoSpeech -> _state.update { it.copy(phase = Phase.IDLE, partial = "", notice = "Không nghe thấy giọng nói") }
                is ListenOutcome.Heard -> {
                    val r = SttPostProcessor.process(outcome.raw, direction.source, outcome.outputStyle)
                    if (!r.meaningful) {
                        _state.update { it.copy(phase = Phase.IDLE, partial = "", notice = "Không nhận ra nội dung") }
                    } else {
                        _state.update { it.withoutImage().copy(input = r.text, partial = "") }
                        runTranslation(r.text, direction, TurnTimings(sttMs = outcome.sttMs), typed = false, inputNotes = emptyList())
                    }
                }
            }
        }
    }

    /** "Dịch" button: the typed (or edited) text in the box, through the text-input rules (R01–R07). */
    fun translateInput(override: Boolean = false, direction: Direction = _state.value.direction, skipMismatch: Boolean = false) {
        if (_state.value.mismatch == null && (override || skipMismatch)) return // the question was answered or dismissed
        val s = _state.value
        if (s.busy) return
        // Typing wins over an open mic: a late transcript must not replace the text being decided on.
        if (s.phase == Phase.LISTENING || s.phase == Phase.LOADING) {
            stopHandle?.stop()
            job?.cancel()
            _state.update { it.copy(phase = Phase.IDLE, partial = "") }
        }
        // R13: a notice of a voice attempt ("Không nghe thấy giọng nói") does not belong to this text.
        _state.update { it.copy(notice = null, mismatch = null) }
        when (val d = c.textRules.decide(s.input, direction, override = override, skipMismatch = skipMismatch)) {
            is InputDecision.Empty -> _state.update { it.copy(emptyTried = true) }
            is InputDecision.TooLong -> Unit // the button is disabled and the counter shows the policy message
            is InputDecision.Mismatch -> _state.update { it.copy(mismatch = d.guess, mismatchText = s.input) }
            is InputDecision.Keep -> {
                c.speaker.stop()
                job?.cancel()
                // R03/R04: the text is kept without the model, so no terms are marked or listed as a translation. Typing
                // just "token" still explains it: the source sentence is looked up (DR-13).
                _state.update {
                    it.copy(
                        phase = Phase.IDLE, translation = d.text, lastSource = d.text, timings = TurnTimings(),
                        typedResult = true, notes = listOf(d.note), checkTerms = emptyList(), termView = null, overlay = null, overlayUnmatched = false,
                    )
                }
                launchSafe {
                    val terms = termsIn(d.text, direction, translation = null)
                    _state.update { if (it.translation == d.text && it.lastSource == d.text) it.copy(termView = terms) else it }
                }
            }
            is InputDecision.Translate -> {
                c.speaker.stop()
                job?.cancel()
                // Lines (a picture's blocks, or lines typed by the user) are translated one by one (TurnRunner.translate).
                val text = if (s.input.lines().count { it.isNotBlank() } > 1) s.input else d.text
                job = launchSafe { runTranslation(text, direction, TurnTimings(), typed = true, inputNotes = d.notes) }
            }
        }
    }

    /** R06 answer: "Đổi sang …" switches the direction and translates; "Vẫn dịch" translates as chosen (logged). */
    fun answerMismatch(switchLanguage: Boolean) {
        val s = _state.value
        val guess = s.mismatch ?: return
        // Answer about the text that was asked about.
        _state.update { it.copy(input = s.mismatchText) }
        if (switchLanguage) {
            // The direction must really change, also if the mic was opened meanwhile: stop it first.
            stopHandle?.stop()
            job?.cancel()
            c.speaker.stop()
            val reversed = s.direction.reverse
            _state.update {
                it.copy(
                    direction = reversed, phase = Phase.IDLE, partial = "", translation = null, lastSource = null, timings = null, notes = emptyList(),
                    termView = null, overlay = null, overlayUnmatched = false,
                )
            }
            preload(delayMs = 0)
            translateInput(direction = reversed, skipMismatch = true)
        } else {
            launchSafe { c.turns.logOverride(s.mismatchText, s.direction, guess.id) }
            translateInput(override = true)
        }
    }

    fun dismissMismatch() = _state.update { it.copy(mismatch = null) }

    private suspend fun runTranslation(text: String, direction: Direction, timings: TurnTimings, typed: Boolean, inputNotes: List<RuleNote>) {
        _state.update { it.copy(phase = Phase.TRANSLATING, notice = null, overlay = null, overlayUnmatched = false) }
        val result = c.turns.translate(text, direction) {
            _state.update { it.copy(notice = SLOW_MT_NOTICE) }
        }
        // The slow-model notice belongs to this call: once it returns there is no Huỷ button to point to.
        _state.update { if (it.notice == SLOW_MT_NOTICE) it.copy(notice = null) else it }
        when (result) {
            MtOutcome.NoTranslator ->
                _state.update {
                    it.copy(phase = Phase.IDLE, translation = null, lastSource = text, timings = timings, typedResult = typed, notes = inputNotes, termView = null)
                }
            is MtOutcome.Failed ->
                _state.update {
                    it.copy(
                        phase = Phase.IDLE, translation = null, notice = result.message, lastSource = text, timings = null, typedResult = typed,
                        notes = inputNotes, termView = null,
                    )
                }
            // R12: no translation is shown; the source stays in the box to be corrected.
            is MtOutcome.Invalid ->
                _state.update {
                    it.copy(
                        phase = Phase.IDLE, translation = null, notice = result.message, lastSource = text, timings = null, typedResult = typed,
                        notes = inputNotes, termView = null,
                    )
                }
            is MtOutcome.Ok -> {
                val withMt = timings.copy(mtMs = result.mtMs)
                // Looked up before the result is shown, so the translation and its terms always belong together.
                val terms = termsIn(text, direction, result.text)
                _state.update {
                    it.copy(
                        phase = Phase.IDLE, translation = result.text, lastSource = text, timings = withMt, typedResult = typed,
                        notes = (inputNotes + result.notes).distinct(), checkTerms = result.checkTerms, termView = terms,
                    )
                }
                drawOverlay(text, result.text)
                // R13: typed text is read only when the user taps the speaker; a spoken turn is read back at once.
                if (!typed) speak(result.text, direction.target) { first -> _state.update { it.copy(timings = withMt.copy(ttsFirstAudioMs = first)) } }
            }
        }
    }

    /**
     * Core glossary terms of the target language in a model translation (a few ms once the glossary is loaded), for
     * the marks and the terms card (DR-12). Core's matcher runs on each line on its own: each source line is
     * translated on its own and the lines joined with '\n' (MtStep), so no term spans a line break; the R09 segments of
     * one over-long line are joined by a space and a term can match across that join (DR-12 §7.1). A glossary that cannot be used gives [TermView.unavailable] (Core: say lookup is
     * unavailable, never an empty result); the translation is shown either way.
     *
     * DR-13: the sentence that was translated ([source]) is looked up the same way in its own language, and
     * [TermLookup] adds loanwords and the app's notes to Core's matches. [translation] null: only the source.
     */
    private suspend fun termsIn(source: String, direction: Direction, translation: String?): TermView = try {
        when (val status = c.glossaryStatus()) {
            is GlossaryStatus.Unavailable -> TermView(unavailable = status.reason)
            is GlossaryStatus.Ready -> withContext(Dispatchers.Default) {
                val g = status.glossary
                val request = "dich#${lookups.incrementAndGet()}"
                fun notesOf(text: String, lang: Lang, request: String): TermNotes {
                    val marks = status.lookup.marks(text, lang)
                    if (Log.isLoggable(GlossaryTrace.TAG, Log.DEBUG)) {
                        Log.d(GlossaryTrace.TAG, GlossaryTrace.lookup(g, status.sha256, request, lang, text, marks))
                    }
                    return TermNotes(g, marks, request, status.sha256)
                }
                val notes = translation?.let { notesOf(it, direction.target, request) } ?: TermNotes()
                TermView(
                    terms = g.termsFound(notes.marks, MAX_TERMS), notes = notes,
                    source = source, sourceNotes = notesOf(source, direction.source, "$request/nguon"),
                )
            }
        }
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        TermView(unavailable = "lỗi khi tra (${e.message ?: e.javaClass.simpleName})")
    }

    /**
     * Dịch trên ảnh: draws [translation] over the picture whose text was translated, one line per block
     * ([OcrText.linesForBlocks]). Runs beside the result card; a newer result or another picture drops it.
     */
    private fun drawOverlay(source: String, translation: String) {
        val s = _state.value
        val page = s.imagePage ?: return
        val blocks = s.imageBlocks
        val texts = OcrText.linesForBlocks(source, translation, blocks.size)
        if (texts == null) {
            _state.update { it.copy(overlayUnmatched = true) }
            return
        }
        launchSafe {
            val drawn = withContext(Dispatchers.Default) { ImageOverlay.render(page, blocks, texts) }
            _state.update { if (it.translation == translation && it.imagePage === page) it.copy(overlay = drawn) else it }
        }
    }

    fun playTranslation() {
        val s = _state.value
        val text = s.translation ?: return
        job?.cancel()
        job = launchSafe { speak(text, s.direction.target) {} }
    }

    fun playSource() {
        val s = _state.value
        val text = s.input.ifBlank { s.lastSource ?: "" }
        if (text.isBlank()) return
        job?.cancel()
        job = launchSafe { speak(text, s.direction.source) {} }
    }

    fun stopSpeaking() = c.speaker.stop()

    /** Abandons a slow translation (the native call cannot be interrupted; its result is dropped). */
    fun cancelTranslation() {
        if (_state.value.phase != Phase.TRANSLATING) return
        job?.cancel()
        _state.update { it.copy(phase = Phase.IDLE, notice = null) }
    }

    private suspend fun speak(text: String, lang: Lang, onFirstAudio: (Long?) -> Unit) {
        _state.update { it.copy(phase = Phase.SPEAKING) }
        try {
            val r = c.speaker.speak(text, lang)
            onFirstAudio(r.firstAudioMs)
        } catch (e: Throwable) {
            if (e is CancellationException) throw e
            _state.update { it.copy(notice = "Không đọc được: ${e.message ?: e.javaClass.simpleName}") }
        } finally {
            _state.update { if (it.phase == Phase.SPEAKING) it.copy(phase = Phase.IDLE) else it }
        }
    }

    override fun onCleared() {
        stopHandle?.stop()
        c.speaker.stop()
    }
}
