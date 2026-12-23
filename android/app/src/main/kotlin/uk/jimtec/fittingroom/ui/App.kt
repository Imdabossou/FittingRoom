package uk.jimtec.fittingroom.ui

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AccountCircle
import androidx.compose.material.icons.filled.Favorite
import androidx.compose.material.icons.filled.Face
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LifecycleStartEffect
import coil3.ImageLoader
import coil3.compose.AsyncImage
import coil3.network.okhttp.OkHttpNetworkFetcherFactory
import coil3.request.ImageRequest
import coil3.request.crossfade
import java.io.File
import uk.jimtec.fittingroom.AppViewModel

val LocalImages = staticCompositionLocalOf<Pair<ImageLoader, (String) -> String>?> { null }

/** An image stored on the server (clothes, photos, looks). */
@Composable
fun ServerImage(name: String, modifier: Modifier = Modifier, scale: ContentScale = ContentScale.Fit, description: String? = null) {
    val (loader, url) = LocalImages.current ?: return
    val ctx = LocalContext.current
    AsyncImage(
        model = ImageRequest.Builder(ctx).data(url(name)).crossfade(true).build(),
        imageLoader = loader, contentDescription = description, contentScale = scale, modifier = modifier,
    )
}

/** Screens that cover everything, including the bottom bar. */
sealed interface Overlay {
    data class Camera(val mode: CameraMode, val kind: String, val label: String) : Overlay
}

@Composable
fun FittingRoomApp(vm: AppViewModel) {
    val snack = remember { SnackbarHostState() }
    LaunchedEffect(Unit) { vm.messageFlow.collect { snack.showSnackbar(it) } }

    if (!vm.signedIn) {
        Scaffold(snackbarHost = { SnackbarHost(snack) }) { pad -> ConnectScreen(vm, Modifier.padding(pad)) }
        return
    }
    val api = vm.api ?: return
    val ctx = LocalContext.current
    val loader = remember(api) {
        // pictures are kept in memory only: photos stay on the server, not in this phone's storage
        File(ctx.cacheDir, "coil3_disk_cache").deleteRecursively() // left by versions up to 0.1.2
        ImageLoader.Builder(ctx).diskCache { null }.components { add(OkHttpNetworkFetcherFactory(callFactory = { api.client })) }.build()
    }
    var tab by rememberSaveable { mutableStateOf("dress") }
    LifecycleStartEffect(api) { vm.refresh(); onStopOrDispose {} }

    CompositionLocalProvider(LocalImages provides (loader to api::imageUrl)) {
        Box(Modifier.fillMaxSize()) {
            Scaffold(
                snackbarHost = { SnackbarHost(snack) },
                bottomBar = {
                    NavigationBar {
                        listOf(
                            Triple("dress", "Dress", Icons.Filled.Face),
                            Triple("closet", "Closet", null),
                            Triple("looks", "Looks", Icons.Filled.Favorite),
                            Triple("me", "Me", Icons.Filled.AccountCircle),
                        ).forEach { (key, label, icon) ->
                            NavigationBarItem(
                                selected = tab == key, onClick = { tab = key },
                                icon = { if (icon != null) Icon(icon, null) else HangerIcon() },
                                label = { Text(label) },
                            )
                        }
                    }
                },
            ) { pad ->
                val m = Modifier.padding(pad)
                when (tab) {
                    "dress" -> DressScreen(vm, m, openCloset = { tab = "closet" }, addPhoto = {
                        vm.overlay = Overlay.Camera(CameraMode.Person, "person", "you")
                    })
                    "closet" -> ClosetScreen(vm, m, capture = { kind, label -> vm.overlay = Overlay.Camera(CameraMode.Item, kind, label) },
                        captured = vm.captured, clearCaptured = { vm.captured = null })
                    "looks" -> LooksScreen(vm, m, openDress = { tab = "dress" })
                    else -> MeScreen(vm, m, addPhoto = { vm.overlay = Overlay.Camera(CameraMode.Person, "person", "you") })
                }
            }
            when (val o = vm.overlay) {
                is Overlay.Camera -> CameraScreen(o.mode, o.kind, o.label,
                    onDone = { shot ->
                        vm.overlay = null
                        if (shot != null) {
                            if (o.mode == CameraMode.Person) vm.addPhoto(shot.bytes)
                            else { vm.captured = Captured(o.kind, o.label, shot); tab = "closet" }
                        }
                    })
                null -> {}
            }
        }
    }
}

/** A photo just taken of a garment, waiting to be cut out and checked. */
data class Captured(val kind: String, val label: String, val shot: Shot)

@Composable
fun HangerIcon(color: Color = androidx.compose.material3.LocalContentColor.current) = KindIcon("top", color, size = androidx.compose.ui.unit.Dp(24f))
