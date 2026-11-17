package uk.jimtec.fittingroom.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.builtins.serializer
import uk.jimtec.fittingroom.AppViewModel
import uk.jimtec.fittingroom.data.json

@Composable
fun MeScreen(vm: AppViewModel, modifier: Modifier, addPhoto: () -> Unit) {
    var confirmDelete by remember { mutableStateOf<Int?>(null) }
    var confirmSignOut by remember { mutableStateOf(false) }
    Column(modifier.fillMaxSize()) {
        // read-only and rarely used things up top; the main action sits at the bottom
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Me", style = MaterialTheme.typography.headlineMedium)
            Text("Appearance", style = MaterialTheme.typography.titleMedium)
            SingleChoiceSegmentedButtonRow(Modifier.fillMaxWidth()) {
                listOf("system" to "System", "light" to "Light", "dark" to "Dark").forEachIndexed { i, (v, n) ->
                    SegmentedButton(vm.theme == v, { vm.chooseTheme(v) }, SegmentedButtonDefaults.itemShape(i, 3)) { Text(n) }
                }
            }
            Text("Server", style = MaterialTheme.typography.titleMedium)
            Text(vm.store.server ?: "", style = MaterialTheme.typography.bodyMedium)
            Text(vm.store.fingerprint ?: "", fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            TextButton({ if (confirmSignOut) vm.signOut() else confirmSignOut = true }) {
                Text(if (confirmSignOut) "Tap again to sign out and forget this server" else "Sign out")
            }
            Text("Privacy", style = MaterialTheme.typography.titleMedium)
            Text("Your photos and clothes are stored on your own server and processed by models running on it. Nothing is sent anywhere else. Deleting a photo deletes the looks made from it.",
                style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        Column(Modifier.fillMaxWidth().padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text("Photos of you", style = MaterialTheme.typography.titleMedium)
            if (vm.photos.isEmpty()) Text("None yet. Clothes are tried on over these photos.", color = MaterialTheme.colorScheme.onSurfaceVariant)
            LazyRow(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                items(vm.photos, key = { it.id }) { p ->
                    val tips = runCatching { json.decodeFromString(ListSerializer(String.serializer()), p.tips ?: "[]") }.getOrDefault(emptyList())
                    Column(Modifier.width(120.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                        ServerImage(p.file, Modifier.size(120.dp, 160.dp).clip(RoundedCornerShape(12.dp))
                            .background(MaterialTheme.colorScheme.surfaceContainer), ContentScale.Crop, "Photo of you")
                        tips.firstOrNull()?.let { Text(it, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant, maxLines = 3) }
                        OutlinedButton({ if (confirmDelete == p.id) { vm.deletePhoto(p.id); confirmDelete = null } else confirmDelete = p.id },
                            Modifier.fillMaxWidth()) { Text(if (confirmDelete == p.id) "Sure?" else "Delete") }
                    }
                }
            }
            Button(addPhoto, Modifier.fillMaxWidth().height(52.dp)) { Text("Add a photo") }
        }
    }
}
