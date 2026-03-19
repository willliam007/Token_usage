#Creer une classe Livre contenant les attributs suivants :

class livres:
        def __init__(self, titre, auteur, annee, isbn):
            self.titre = titre
            self.auteur = auteur
            self.annee = annee
            self.isbn = isbn



        def afficher(self):
              return print(f"titre du libre {self.titre} auteur: {self.auteur} année:{self.annee}")
        
        def toFile(self):
              return f"titre : titre {self.titre} auteur : {self.auteur} année : {self.annee} isbn : {self.isbn}"
              
        #2. gestion du stokage dans un fichier 

def sauvegarder_livre(self, livre): 
     with open("librairie.txt", "a", encoding="utf-8") as f:
          f.write(livre.toFile())
      
def charger_livres(self):
      livre=[]
      with open("livrairie.txt", "r", encoding="utf-8") as f:
            for line in f:
                  path=line.strip().split(";")
                  if len(path) == 4:
                        titre, auteur, annee , isbn = path
                        livre.append(livres(titre,auteur,annee,isbn))
      return livre



import tkinter as tk
from tkinter import messagebox

def ajouter_livre():
    titre = entry_titre.get()
    auteur = entry_auteur.get()
    annee = entry_annee.get()
    isbn = entry_isbn.get()

    if titre and auteur and annee and isbn:
        livre = livre(titre, auteur, annee, isbn)
        sauvegarder_livre(livre)
        messagebox.showinfo("Livre ajouté avec succès !")
        entry_titre.delete(0, tk.END)
        entry_auteur.delete(0, tk.END)
        entry_annee.delete(0, tk.END)
        entry_isbn.delete(0, tk.END)
    else:
        messagebox.showwarning("Erreur", "Veuillez remplir tous les champs.")


def afficher_livres():
    liste_livres = charger_livres()
    text_affichage.delete("1.0", tk.END)
    if liste_livres:
        for livre in liste_livres:
            text_affichage.insert(tk.END, livre.afficher() + "\n")
    else:
        text_affichage.insert(tk.END, "Aucun livre enregistré.\n")




fenetre = tk.Tk()
fenetre.title("Gestion de la Bibliothèque")


tk.Label(fenetre, text="Titre :").grid(row=0, column=0, sticky="e")
entry_titre = tk.Entry(fenetre, width=40)
entry_titre.grid(row=0, column=1)

tk.Label(fenetre, text="Auteur :").grid(row=1, column=0, sticky="e")
entry_auteur = tk.Entry(fenetre, width=40)
entry_auteur.grid(row=1, column=1)

tk.Label(fenetre, text="Année :").grid(row=2, column=0, sticky="e")
entry_annee = tk.Entry(fenetre, width=40)
entry_annee.grid(row=2, column=1)

tk.Label(fenetre, text="ISBN :").grid(row=3, column=0, sticky="e")
entry_isbn = tk.Entry(fenetre, width=40)
entry_isbn.grid(row=3, column=1)


btn_ajouter = tk.Button(fenetre, text="Ajouter Livre", command=ajouter_livre)
btn_ajouter.grid(row=4, column=0, pady=10)

btn_afficher = tk.Button(fenetre, text="Afficher Livres", command=afficher_livres)
btn_afficher.grid(row=4, column=1, pady=10)
btn_afficher["fg"] = "green"


text_affichage = tk.Text(fenetre, width=60, height=15)
text_affichage.grid(row=5, column=0, columnspan=2, pady=10)

btn_afficher = tk.Button(fenetre, text="fermer", command=afficher_livres)
btn_afficher.grid(row=6, column=0, columnspan=2, pady=10)

fenetre.mainloop()
