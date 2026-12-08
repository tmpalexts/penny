# Modelli Nina e Buddy forniti dall'utente

I file `Nina_corpo_coda.glb` e `Buddy_corpo_coda.glb` provengono
dall'archivio `Nina_Buddy_demo_interazioni.zip` allegato alla richiesta di
sostituzione grafica. Sono modelli 3D con rig e 21 clip ciascuno.

Il README originale (`README_interazioni.txt`) segnala che 17 delle 20
azioni principali sono bozze procedurali e che deformazioni, contatti e
compatibilità non sono verificati. Le azioni vengono quindi usate come
pose degli stati, senza presentarle come animazioni rifinite.

I modelli non hanno texture: i materiali sono colori associati alle
primitive. `tools/import_gltf_assets.py` li converte nel formato P3D del
progetto, conservando geometria, normali, materiali e pose campionate.

Prima di una distribuzione pubblica occorre verificare i diritti indicati
nel README originale: l'utente riferisce che i modelli sono stati creati da
zero, ma non è allegata una licenza specifica per le mesh.
