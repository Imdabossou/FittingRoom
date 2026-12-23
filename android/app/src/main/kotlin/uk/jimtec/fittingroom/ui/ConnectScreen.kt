package uk.jimtec.fittingroom.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.launch
import uk.jimtec.fittingroom.AppViewModel

@Composable
fun ConnectScreen(vm: AppViewModel, modifier: Modifier) {
    var address by rememberSaveable { mutableStateOf(vm.store.server ?: "") }
    var passcode by rememberSaveable { mutableStateOf("") }
    var fingerprint by rememberSaveable { mutableStateOf<String?>(null) }
    var error by rememberSaveable { mutableStateOf<String?>(null) }
    var working by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()

    Column(modifier.fillMaxSize().imePadding().padding(horizontal = 20.dp)) {
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(14.dp)) {
            Spacer(Modifier.height(32.dp))
            Text("FittingRoom", style = MaterialTheme.typography.displaySmall)
            Text("Connect to your FittingRoom server. It prints its address, passcode and fingerprint when it starts.",
                color = MaterialTheme.colorScheme.onSurfaceVariant)
            OutlinedTextField(address, { address = it; fingerprint = null; error = null }, Modifier.fillMaxWidth(),
                label = { Text("Server address") }, placeholder = { Text("192.168.1.20:8720") }, singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri), enabled = !working)
            OutlinedTextField(passcode, { passcode = it; error = null }, Modifier.fillMaxWidth(),
                label = { Text("Passcode") }, singleLine = true, visualTransformation = PasswordVisualTransformation(),
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.NumberPassword), enabled = !working)
            fingerprint?.let { fp ->
                Card(Modifier.fillMaxWidth()) {
                    Column(Modifier.padding(16.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        val changed = vm.knownFingerprint(address) != null
                        Text(if (changed) "This server's fingerprint has changed" else "Check the fingerprint", style = MaterialTheme.typography.titleMedium)
                        if (changed) Text("It isn't the one you trusted before. That's expected if you set the server up again; otherwise something else may be answering at this address.",
                            style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.error)
                        Text("Only continue if this matches the fingerprint your server printed. The app will then trust this server and nothing else at this address.",
                            style = MaterialTheme.typography.bodyMedium)
                        Text(fp, fontFamily = FontFamily.Monospace, style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
            error?.let { Text(it, color = MaterialTheme.colorScheme.error) }
        }
        // the action stays in the same place at the bottom through the whole flow
        Row(Modifier.fillMaxWidth().padding(vertical = 16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            if (fingerprint != null) {
                OutlinedButton({ fingerprint = null }, Modifier.weight(1f).height(52.dp), enabled = !working) { Text("Cancel") }
            }
            Button(
                onClick = {
                    working = true; error = null
                    scope.launch {
                        try {
                            val fp = fingerprint
                            if (fp == null) {
                                val seen = vm.inspect(address)
                                // signing in again to a server already checked: no need to compare it twice
                                if (seen.equals(vm.knownFingerprint(address), ignoreCase = true)) vm.connect(address, seen, passcode)
                                else fingerprint = seen
                            } else vm.connect(address, fp, passcode)
                        } catch (e: CancellationException) {
                            throw e
                        } catch (e: Exception) {
                            error = e.message ?: "Couldn't connect."
                        }
                        working = false
                    }
                },
                modifier = Modifier.weight(1f).height(52.dp),
                enabled = !working && address.isNotBlank() && passcode.isNotBlank(),
            ) { Text(if (fingerprint == null) "Connect" else "Trust and sign in") }
        }
    }
}
