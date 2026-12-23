package uk.jimtec.fittingroom

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job as CoJob
import kotlinx.coroutines.cancelChildren
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.launch
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonPrimitive
import uk.jimtec.fittingroom.data.Api
import uk.jimtec.fittingroom.data.ApiException
import uk.jimtec.fittingroom.data.Item
import uk.jimtec.fittingroom.data.Look
import uk.jimtec.fittingroom.data.Outfit
import uk.jimtec.fittingroom.data.PersonCheck
import uk.jimtec.fittingroom.data.Photo
import uk.jimtec.fittingroom.data.Preview
import uk.jimtec.fittingroom.data.Store
import uk.jimtec.fittingroom.data.json
import uk.jimtec.fittingroom.data.normaliseAddress
import uk.jimtec.fittingroom.ui.Captured
import uk.jimtec.fittingroom.ui.Overlay

/** A render in progress, shown over the mirror. */
data class Busy(val stage: String, val progress: Float, val ahead: Int = 0)

class AppViewModel(app: Application) : AndroidViewModel(app) {
    val store = Store(app)

    var api by mutableStateOf<Api?>(null); private set
    var signedIn by mutableStateOf(false); private set
    var theme by mutableStateOf(store.theme); private set

    var items by mutableStateOf<List<Item>>(emptyList()); private set
    var photos by mutableStateOf<List<Photo>>(emptyList()); private set
    /** False until the first answer (or failure), so an empty closet isn't announced before it has loaded. */
    var loaded by mutableStateOf(false); private set
    var offline by mutableStateOf(false); private set

    // the camera and the photo it just took live here so that turning the phone doesn't lose them
    var overlay by mutableStateOf<Overlay?>(null)
    var captured by mutableStateOf<Captured?>(null)

    // Dress screen
    var photoId by mutableIntStateOf(store.photo); private set
    var pick by mutableStateOf(store.pick); private set
    var look by mutableStateOf<Look?>(null); private set
    var showOriginal by mutableStateOf(false)
    var busy by mutableStateOf<Busy?>(null); private set
    var why by mutableStateOf<String?>(null)

    private val messages = Channel<String>(Channel.BUFFERED)
    val messageFlow = messages.receiveAsFlow()
    fun say(m: String) { messages.trySend(m) }

    init {
        val s = store.server; val fp = store.fingerprint
        if (s != null && fp != null) {
            api = Api(s, fp) { store.token }
            signedIn = store.token != null
        }
    }

    fun chooseTheme(t: String) { store.theme = t; theme = t }

    // ---- connecting ---------------------------------------------------------------------------
    fun normalise(address: String) = normaliseAddress(address)

    suspend fun inspect(address: String): String = Api.inspect(normalise(address)).second

    /** The fingerprint already trusted for this address, if there is one. */
    fun knownFingerprint(address: String) = store.fingerprint?.takeIf { store.server == normalise(address) }

    /** After the person has checked the fingerprint. */
    suspend fun connect(address: String, fingerprint: String, passcode: String) {
        val base = normalise(address)
        val a = Api(base, fingerprint) { null }
        val tok = a.login(passcode)
        store.server = base; store.fingerprint = fingerprint; store.token = tok
        api = Api(base, fingerprint) { store.token }
        signedIn = true
    }

    fun signOut() {
        viewModelScope.coroutineContext.cancelChildren()
        store.forgetServer()
        api = null; signedIn = false; items = emptyList(); photos = emptyList(); look = null
        busy = null; why = null; loaded = false; offline = false; captured = null; overlay = null
        photoId = 0; pick = emptyMap()
    }

    private suspend fun <T> guarded(onError: (String) -> Unit = ::say, block: suspend (Api) -> T): T? {
        val a = api ?: return null
        return try { block(a).also { offline = false } } catch (e: CancellationException) {
            throw e // not a failure: a newer choice replaced this one, or its screen closed
        } catch (e: ApiException) {
            if (e.status == 401) { signedIn = false; store.token = null; say("Sign in again.") } else onError(e.message ?: "That didn't work.")
            null
        } catch (e: Exception) {
            offline = true
            onError("Can't reach the server: ${e.message ?: e.javaClass.simpleName}")
            null
        }
    }

    private var refreshJob: CoJob? = null
    /** Runs whenever the app comes to the front: others in the house may have changed things. */
    fun refresh() {
        refreshJob?.cancel()
        refreshJob = viewModelScope.launch { load(); loaded = true }
    }

    private suspend fun load() {
        guarded { a ->
            items = a.items(); photos = a.photos()
            if (photos.none { it.id == photoId }) choosePhoto(photos.firstOrNull()?.id ?: 0)
            val tryable = items.filter { it.tryable }.map { it.id }.toSet()
            pick = pick.filterValues { it in tryable }
            showLatest()
        }
    }

    // ---- dress ------------------------------------------------------------------------------
    fun currentPhoto() = photos.firstOrNull { it.id == photoId }
    fun picked(): List<Int> = listOf("dress", "lower", "upper", "outer").mapNotNull { pick[it] }

    fun choosePhoto(id: Int) { photoId = id; store.photo = id; showLatest() }

    fun choose(slot: String, id: Int?) {
        val p = pick.toMutableMap()
        if (id == null) p.remove(slot) else p[slot] = id
        if (id != null && slot == "dress") { p.remove("upper"); p.remove("lower") }
        if (id != null && (slot == "upper" || slot == "lower")) p.remove("dress")
        pick = p; store.pick = p; why = null
        showLatest()
    }

    fun setOutfit(ids: List<Int>, reason: String) {
        val p = mutableMapOf<String, Int>()
        ids.forEach { id -> items.firstOrNull { it.id == id }?.let { p[it.slot] = it.id } }
        pick = p; store.pick = p; why = reason
        showLatest()
    }

    private var latestJob: CoJob? = null
    /** Show the newest render of the chosen outfit if there is one, else the plain photo. */
    fun showLatest() {
        latestJob?.cancel()
        latestJob = viewModelScope.launch {
            val ids = picked()
            val l = if (photoId != 0 && ids.isNotEmpty()) guarded { it.latestLook(photoId, ids) } else null
            if (l?.id != look?.id) showOriginal = false
            look = l
        }
    }

    /** seed == null: newest render or a first one. A seed asks for another version. */
    fun tryOn(seed: Int? = null) = viewModelScope.launch {
        val ids = picked(); val photo = photoId
        if (photo == 0 || ids.isEmpty() || busy != null) return@launch
        busy = Busy("Starting", 0f); why = null
        guarded { a ->
            val (done, job) = a.tryOn(photo, ids, seed)
            val result = done ?: a.wait(job!!) { j ->
                busy = Busy(
                    if (j.state == "queued" && (j.ahead ?: 0) > 0) "Waiting for ${j.ahead} other job${if (j.ahead == 1) "" else "s"}"
                    else j.stage ?: "Working",
                    j.progress.toFloat(), j.ahead ?: 0,
                )
            }.result?.let { json.decodeFromJsonElement(Look.serializer(), it) }
            // only show it if neither the outfit nor the photo was changed while it rendered
            if (ids == picked() && photo == photoId) { latestJob?.cancel(); look = result; showOriginal = false } else showLatest()
        }
        busy = null
    }

    fun toggleSaved() = viewModelScope.launch {
        val l = look ?: return@launch
        guarded { it.saveLook(l.id, l.saved == 0) }?.let {
            if (look?.id == l.id) look = l.copy(saved = if (l.saved == 0) 1 else 0)
            say(if (l.saved == 0) "Saved to Looks." else "Removed from Looks.")
        }
    }

    // ---- looks ------------------------------------------------------------------------------
    suspend fun looks(saved: Boolean): List<Look>? = guarded { it.looks(saved) }
    suspend fun deleteLook(id: Int) { guarded { it.deleteLook(id) } ?: return; if (look?.id == id) showLatest() }
    suspend fun woreLook(l: Look) {
        val ids = json.decodeFromString(ListSerializer(Int.serializer()), l.items)
        guarded { a ->
            for (id in ids) try { a.editItem(id, worn = true) } catch (e: ApiException) {
                if (e.status != 404) throw e // 404: that item has been deleted since
            }
            items = a.items()
        } ?: return
        say("Noted. Suggestions will favour things you wear less.")
    }

    // ---- photos of you ------------------------------------------------------------------------
    fun addPhoto(bytes: ByteArray) = viewModelScope.launch {
        say("Checking the photo…")
        refreshJob?.join() // coming back from the gallery started one, and its older list must not land last
        guarded { a ->
            val job = a.addPhoto(bytes)
            photos = a.photos()
            photos.firstOrNull()?.let { choosePhoto(it.id) }
            val check = a.wait(job).result?.let { json.decodeFromJsonElement(PersonCheck.serializer(), it) }
            photos = a.photos()
            say(check?.tips?.firstOrNull() ?: "Looks good. Try something on.")
        }
    }

    fun deletePhoto(id: Int) = viewModelScope.launch {
        guarded { a -> a.deletePhoto(id); photos = a.photos() }
        if (photoId == id) choosePhoto(photos.firstOrNull()?.id ?: 0)
    }

    // ---- clothes ----------------------------------------------------------------------------
    suspend fun preview(bytes: ByteArray, guide: List<Float>?, onError: (String) -> Unit): Preview? =
        guarded(onError) { it.previewItem(bytes, guide) }

    fun addItem(kind: String, p: Preview) = viewModelScope.launch {
        guarded { a ->
            val job = a.addItem(kind, p)
            items = a.items()
            say("Added. Naming it…")
            waitForName(a, job)
        }
    }

    fun nameAgain(id: Int) = viewModelScope.launch {
        guarded { a ->
            val job = a.retag(id)
            items = a.items()
            waitForName(a, job)
        }
    }

    private suspend fun waitForName(a: Api, job: String) {
        val t = try { a.wait(job) } catch (e: ApiException) { items = a.items(); throw e }
        items = a.items()
        val name = (t.result as? JsonObject)?.get("name")?.jsonPrimitive?.content
        if (name != null) say("Named it: $name")
    }

    /** name: null if it wasn't changed, so a name the server gave it meanwhile stays. */
    fun editItem(id: Int, name: String?, slot: String) = viewModelScope.launch {
        guarded { a -> a.editItem(id, name = name, slot = slot); items = a.items() } ?: return@launch
        if (pick.any { it.value == id && it.key != slot }) { // it moved to another rail
            pick = pick.filterValues { it != id }; store.pick = pick
        }
        say("Saved.")
        showLatest()
    }

    fun deleteItem(id: Int) = viewModelScope.launch {
        guarded { a -> a.deleteItem(id); items = a.items() } ?: return@launch
        pick = pick.filterValues { it != id }; store.pick = pick
        say("Deleted.")
        showLatest()
    }

    suspend fun suggest(occasion: String, weather: String, onWait: (String) -> Unit, onError: (String) -> Unit): List<Outfit>? =
        guarded(onError) { a ->
            val job = a.suggest(occasion, weather)
            val r = a.wait(job) { j -> if (j.state == "queued" && (j.ahead ?: 0) > 0) onWait("Waiting for ${j.ahead} other job${if (j.ahead == 1) "" else "s"}.") }
            r.result?.let { json.decodeFromJsonElement(ListSerializer(Outfit.serializer()), it) } ?: emptyList()
        }
}
