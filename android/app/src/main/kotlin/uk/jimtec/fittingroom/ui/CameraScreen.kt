package uk.jimtec.fittingroom.ui

import android.Manifest
import android.content.pm.PackageManager
import android.net.Uri
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.PickVisualMediaRequest
import androidx.activity.result.contract.ActivityResultContracts
import androidx.camera.core.CameraSelector
import androidx.camera.core.ImageCapture
import androidx.camera.core.ImageCaptureException
import androidx.camera.core.Preview
import androidx.camera.core.UseCaseGroup
import androidx.camera.lifecycle.ProcessCameraProvider
import androidx.camera.view.PreviewView
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.ContextCompat
import androidx.lifecycle.compose.LocalLifecycleOwner
import java.io.File
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import uk.jimtec.fittingroom.data.readPicture

enum class CameraMode { Item, Person }

/** A photo, and where the outline was in it (fractions), when it came from the live camera. */
class Shot(val bytes: ByteArray, val guide: List<Float>?)

private const val NO_CAMERA = "The camera didn't open. You can choose a photo from the gallery instead."

private fun guideFor(mode: CameraMode) =
    if (mode == CameraMode.Person) listOf(0.14f, 0.03f, 0.86f, 0.97f) else listOf(0.08f, 0.10f, 0.92f, 0.90f)

@Composable
fun CameraScreen(mode: CameraMode, kind: String, label: String, onDone: (Shot?) -> Unit) {
    val ctx = LocalContext.current
    val owner = LocalLifecycleOwner.current
    val scope = rememberCoroutineScope()
    var granted by remember {
        mutableStateOf(ContextCompat.checkSelfPermission(ctx, Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED)
    }
    var problem by remember { mutableStateOf<String?>(null) }
    var reading by remember { mutableStateOf(false) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted = it }
    LaunchedEffect(Unit) { if (!granted) ask.launch(Manifest.permission.CAMERA) }
    val gallery = rememberLauncherForActivityResult(ActivityResultContracts.PickVisualMedia()) { uri: Uri? ->
        if (uri != null) scope.launch {
            problem = null; reading = true
            val bytes = readPicture(ctx, uri)
            reading = false
            if (bytes != null) onDone(Shot(bytes, null)) else problem = "That picture couldn't be opened. Try another one."
        }
    }
    BackHandler { onDone(null) }
    // the camera screen is always black, so its status bar icons must be light whatever the theme
    val view = androidx.compose.ui.platform.LocalView.current
    DisposableEffect(Unit) {
        val window = (view.context as android.app.Activity).window
        val bars = androidx.core.view.WindowCompat.getInsetsController(window, view)
        val was = bars.isAppearanceLightStatusBars to bars.isAppearanceLightNavigationBars
        bars.isAppearanceLightStatusBars = false; bars.isAppearanceLightNavigationBars = false
        onDispose { bars.isAppearanceLightStatusBars = was.first; bars.isAppearanceLightNavigationBars = was.second }
    }

    var front by remember { mutableStateOf(mode == CameraMode.Person) }
    var timer by remember { mutableIntStateOf(if (mode == CameraMode.Person) 10 else 0) }
    var countdown by remember { mutableIntStateOf(0) }
    var shooting by remember { mutableStateOf(false) }
    val capture = remember { ImageCapture.Builder().setCaptureMode(ImageCapture.CAPTURE_MODE_MAXIMIZE_QUALITY).build() }
    val previewView = remember { PreviewView(ctx).apply { scaleType = PreviewView.ScaleType.FILL_CENTER } }
    val guide = guideFor(mode)

    // Bind the camera once the view has a size, so the photo is cropped to exactly what's on screen
    // and the outline's position in the photo is the same as on screen.
    DisposableEffect(granted, front) {
        var provider: ProcessCameraProvider? = null
        var gone = false // closed before the camera was ready: opening it now would leave it running
        if (granted) {
            val future = ProcessCameraProvider.getInstance(ctx)
            future.addListener({
                if (gone) return@addListener
                val p = runCatching { future.get() }.getOrNull()
                if (p == null) { problem = NO_CAMERA; return@addListener }
                provider = p
                previewView.post {
                    if (gone) return@post
                    val vp = previewView.viewPort ?: return@post
                    val preview = Preview.Builder().build().also { it.surfaceProvider = previewView.surfaceProvider }
                    val group = UseCaseGroup.Builder().setViewPort(vp).addUseCase(preview).addUseCase(capture).build()
                    val sides = listOf(CameraSelector.DEFAULT_BACK_CAMERA, CameraSelector.DEFAULT_FRONT_CAMERA)
                    val want = sides[if (front) 1 else 0]
                    runCatching {
                        p.unbindAll()
                        p.bindToLifecycle(owner, if (p.hasCamera(want)) want else sides.first { it != want }, group)
                    }.onSuccess { problem = null }.onFailure { problem = NO_CAMERA }
                }
            }, ContextCompat.getMainExecutor(ctx))
        }
        onDispose { gone = true; provider?.unbindAll() }
    }

    var open by remember { mutableStateOf(true) }
    DisposableEffect(Unit) { onDispose { open = false } }
    fun shoot() = scope.launch {
        shooting = true; problem = null
        for (n in timer downTo 1) { countdown = n; delay(1000) }
        countdown = 0
        val file = File(ctx.cacheDir, "shot.jpg")
        val opts = ImageCapture.OutputFileOptions.Builder(file).build()
        capture.takePicture(opts, ContextCompat.getMainExecutor(ctx), object : ImageCapture.OnImageSavedCallback {
            override fun onImageSaved(r: ImageCapture.OutputFileResults) {
                val bytes = file.readBytes(); file.delete()
                if (open) onDone(Shot(bytes, if (mode == CameraMode.Person) null else guide))
            }
            override fun onError(e: ImageCaptureException) {
                file.delete(); shooting = false; problem = "The photo didn't come out. Try again."
            }
        })
    }

    Column(Modifier.fillMaxSize().background(Color.Black)) {
        Column(Modifier.fillMaxWidth().statusBarsPadding().padding(16.dp, 12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(if (mode == CameraMode.Person) "Stand inside the outline" else "Fit the ${label.lowercase()} inside the outline",
                    Modifier.weight(1f), color = Color.White, style = MaterialTheme.typography.titleMedium)
                // set once per session, so it lives up here rather than among the controls used every shot
                if (mode == CameraMode.Person) TextButton({ timer = if (timer == 0) 10 else 0 }) {
                    Text(if (timer == 0) "Timer off" else "Timer 10s", color = Color.White)
                }
            }
            Text(
                if (mode == CameraMode.Person) "Full length, facing the camera, arms a little away from your sides. Prop the phone at waist height and use the timer."
                else "Lay it flat on a plain sheet or floor that contrasts with it. Shoot from straight above, no shadows across it.",
                color = Color.White.copy(alpha = 0.8f), style = MaterialTheme.typography.bodySmall,
            )
        }
        Box(Modifier.weight(1f).fillMaxWidth()) {
            if (granted) {
                AndroidView({ previewView }, Modifier.fillMaxSize())
                Canvas(Modifier.fillMaxSize()) {
                    val r = Rect(guide[0] * size.width, guide[1] * size.height, guide[2] * size.width, guide[3] * size.height)
                    val dim = Color.Black.copy(alpha = 0.45f)
                    drawRect(dim, Offset.Zero, Size(size.width, r.top))
                    drawRect(dim, Offset(0f, r.bottom), Size(size.width, size.height - r.bottom))
                    drawRect(dim, Offset(0f, r.top), Size(r.left, r.height))
                    drawRect(dim, Offset(r.right, r.top), Size(size.width - r.right, r.height))
                    drawPath(shapeIn(kind, r), Color.White, style = Stroke(width = 2.5.dp.toPx(),
                        pathEffect = PathEffect.dashPathEffect(floatArrayOf(9.dp.toPx(), 7.dp.toPx()))))
                }
                val note = if (reading) "Opening the picture…" else problem
                note?.let {
                    Text(it, Modifier.align(Alignment.Center).padding(24.dp).background(Color.Black.copy(alpha = 0.7f)).padding(12.dp), color = Color.White)
                }
                if (countdown > 0) Text("$countdown", Modifier.align(Alignment.Center), color = Color.White,
                    fontSize = 96.sp, fontWeight = FontWeight.Bold)
            } else {
                Column(Modifier.align(Alignment.Center).padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    Text("The camera needs permission. You can choose a photo instead.", color = Color.White)
                    (if (reading) "Opening the picture…" else problem)?.let { Text(it, color = Color.White) }
                    Button({ ask.launch(Manifest.permission.CAMERA) }) { Text("Allow camera") }
                }
            }
        }
        Row(Modifier.fillMaxWidth().navigationBarsPadding().padding(12.dp, 16.dp), verticalAlignment = Alignment.CenterVertically) {
            Row(Modifier.weight(1f)) { TextButton({ onDone(null) }) { Text("Cancel", color = Color.White) } }
            Box(
                Modifier.size(76.dp).border(4.dp, Color.White, CircleShape).padding(8.dp)
                    .background(if (shooting) Color.White else Color.White.copy(alpha = 0.2f), CircleShape)
                    .semantics { contentDescription = "Take photo" }
                    .then(if (granted && !shooting && !reading) Modifier.clickableNoRipple { shoot() } else Modifier),
            )
            Row(Modifier.weight(1f), horizontalArrangement = Arrangement.End) {
                TextButton({ front = !front }) { Text("Flip", color = Color.White) }
                TextButton({ gallery.launch(PickVisualMediaRequest(ActivityResultContracts.PickVisualMedia.ImageOnly)) }) {
                    Text("Gallery", color = Color.White)
                }
            }
        }
    }
}
