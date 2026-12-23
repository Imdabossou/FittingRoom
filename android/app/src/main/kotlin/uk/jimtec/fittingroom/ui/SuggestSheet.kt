package uk.jimtec.fittingroom.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import uk.jimtec.fittingroom.AppViewModel
import uk.jimtec.fittingroom.data.Outfit

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun SuggestSheet(vm: AppViewModel, close: () -> Unit) {
    val scope = rememberCoroutineScope()
    var occasion by remember { mutableStateOf<String?>(null) }
    var weather by remember { mutableStateOf<String?>(null) }
    var status by remember { mutableStateOf<String?>(null) }
    var working by remember { mutableStateOf(false) }
    var results by remember { mutableStateOf<List<Outfit>>(emptyList()) }

    ModalBottomSheet(close, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.padding(horizontal = 16.dp).navigationBarsPadding()) {
            Column(Modifier.weight(1f, fill = false).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                results.forEach { o ->
                    val its = o.items.mapNotNull { id -> vm.items.firstOrNull { it.id == id } }
                    Card({ vm.setOutfit(o.items, o.why); close() }, Modifier.fillMaxWidth()) {
                        Row(Modifier.padding(12.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                its.forEach { ServerImage(it.file_cut, Modifier.size(56.dp)) }
                            }
                            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                                Text(its.joinToString(" with ") { it.name }, style = MaterialTheme.typography.titleSmall)
                                Text(o.why, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            }
                        }
                    }
                }
                status?.let { Text(it, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            }
            Text("What's it for?", Modifier.padding(top = 12.dp), style = MaterialTheme.typography.titleMedium)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("Everyday", "Work", "Night out", "Date", "Gym", "Smart event", "Lazy day").forEach {
                    FilterChip(occasion == it, { occasion = if (occasion == it) null else it }, { Text(it) })
                }
            }
            Text("Weather", Modifier.padding(top = 8.dp), style = MaterialTheme.typography.titleMedium)
            FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                listOf("Cold", "Mild", "Warm", "Hot", "Rainy").forEach {
                    FilterChip(weather == it, { weather = if (weather == it) null else it }, { Text(it) })
                }
            }
            Button(
                {
                    working = true; status = "Thinking about it…"
                    scope.launch {
                        var failed: String? = null
                        results = vm.suggest(occasion ?: "", weather ?: "", onWait = { status = it }, onError = { failed = it }) ?: emptyList()
                        status = failed ?: if (results.isEmpty()) "No outfit fitted. Try another occasion." else "Pick one to put it on the rails."
                        working = false
                    }
                },
                Modifier.fillMaxWidth().padding(vertical = 12.dp).height(52.dp), enabled = !working,
            ) { Text("Suggest outfits") }
        }
    }
}
